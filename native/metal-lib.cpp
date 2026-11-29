// Link typed AIR bitcode into the Metal library container consumed by Metal.
// Stage metadata and function constants are read from LLVM objects throughout.
#include "llvm/ADT/SmallPtrSet.h"
#include "llvm/ADT/StringSet.h"
#include "llvm/ADT/StringExtras.h"
#include "llvm/Pass.h"
#include "llvm/Bitcode/BitcodeReader.h"
#include "llvm/Bitcode/BitcodeWriter.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/Function.h"
#include "llvm/IR/Instructions.h"
#include "llvm/IR/IntrinsicInst.h"
#include "llvm/IR/LegacyPassManager.h"
#include "llvm/IR/Module.h"
#include "llvm/Linker/Linker.h"
#include "llvm/Support/Endian.h"
#include "llvm/Support/FileUtilities.h"
#include "llvm/Support/MemoryBuffer.h"
#include "llvm/Support/Regex.h"
#include "llvm/Support/SHA256.h"
#include "llvm/Support/raw_ostream.h"
#include "llvm/Transforms/IPO.h"
#include "llvm/Transforms/IPO/Internalize.h"
#include "llvm/Transforms/Utils/Cloning.h"
#include <array>
#include <cstdlib>
#include <set>
#include <string>
#include <vector>

using namespace llvm;

namespace {
[[noreturn]] void fail(const Twine &message) {
  errs() << "metal-lib: " << message << '\n';
  std::exit(1);
}

template <typename T> T take(Expected<T> value) {
  if (!value)
    fail(toString(value.takeError()));
  return std::move(*value);
}

void integer(std::string &out, uint64_t value, unsigned bytes) {
  for (unsigned i = 0; i < bytes; ++i)
    out.push_back(static_cast<char>(value >> (8 * i)));
}

void cstring(std::string &out, StringRef value) {
  out.append(value.data(), value.size());
  out.push_back('\0');
}

void tag(std::string &out, StringRef name, StringRef data) {
  if (data.size() > UINT16_MAX)
    fail("library metadata exceeds 65535 bytes");
  out += name.str();
  integer(out, data.size(), 2);
  out += data.str();
}

void record(std::string &out, StringRef payload) {
  if (payload.size() > UINT32_MAX - 8)
    fail("library record is too large");
  integer(out, payload.size() + 8, 4);
  out += payload.str();
  out += "ENDT";
}

StringRef text(const Metadata *value) {
  auto *s = dyn_cast_or_null<MDString>(value);
  return s ? s->getString() : StringRef();
}

uint64_t number(const MDNode &node, unsigned index) {
  if (index < node.getNumOperands())
    if (auto *n = mdconst::dyn_extract_or_null<ConstantInt>(node.getOperand(index)))
      return n->getZExtValue();
  fail("expected an integer in AIR metadata");
}

MDNode &child(const MDNode &node, unsigned index) {
  if (index < node.getNumOperands())
    if (auto *n = dyn_cast_or_null<MDNode>(node.getOperand(index)))
      return *n;
  fail("expected a node in AIR metadata");
}

int field(const MDNode &node, StringRef name) {
  for (unsigned i = 0; i < node.getNumOperands(); ++i)
    if (text(node.getOperand(i)) == name)
      return i;
  return -1;
}

StringRef stringField(const MDNode &node, StringRef name) {
  int index = field(node, name);
  if (index >= 0 && unsigned(index + 1) < node.getNumOperands())
    return text(node.getOperand(index + 1));
  fail("missing AIR field " + name);
}

unsigned metalType(StringRef name) {
  unsigned lanes = 1;
  if (!name.empty() && name.back() >= '2' && name.back() <= '4') {
    lanes = name.back() - '0';
    name = name.drop_back();
  }
  static const std::pair<StringRef, unsigned> types[] = {
    {"float", 3}, {"half", 16}, {"int", 29}, {"uint", 33}, {"short", 37},
    {"ushort", 41}, {"char", 45}, {"uchar", 49}, {"bool", 53}, {"long", 81}, {"ulong", 85}
  };
  for (auto type : types)
    if (name == type.first && (name != "bool" || lanes == 1))
      return type.second + lanes - 1;
  fail("unsupported reflected Metal type " + name);
}

struct Stage { const char *name; uint8_t tag; };
constexpr Stage stages[] = {{"vertex", 0}, {"fragment", 1}, {"kernel", 2},
    {"visible", 4}, {"intersection", 6}, {"mesh", 7}, {"object", 8}};

Function &entryFunction(const MDNode &node) {
  if (node.getNumOperands() >= 3)
    if (auto *ref = dyn_cast_or_null<ValueAsMetadata>(node.getOperand(0)))
      if (auto *fn = dyn_cast<Function>(ref->getValue()))
        if (!fn->isDeclaration())
          return *fn;
  fail("invalid AIR entry point");
}

struct Entry {
  const Stage *stage;
  std::string name;
};

std::vector<Entry> entries(Module &module) {
  std::vector<Entry> result;
  for (const Stage &stage : stages) {
    auto *group = module.getNamedMetadata((Twine("air.") + stage.name).str());
    if (group)
      for (const auto *node : group->operands())
        result.push_back({&stage, entryFunction(*node).getName().str()});
  }
  return result;
}

using Versions = std::array<uint16_t, 4>;
Versions versions(const Module &module) {
  Versions result{};
  unsigned at = 0;
  for (auto name : {"air.version", "air.language_version"}) {
    auto *group = module.getNamedMetadata(name);
    if (!group || group->getNumOperands() != 1)
      fail(Twine("missing ") + name);
    auto &node = *group->getOperand(0);
    unsigned first = at == 0 ? 0 : 1;
    for (unsigned i = first; i < first + 2; ++i) {
      uint64_t value = number(node, i);
      if (value > UINT16_MAX)
        fail("invalid AIR version");
      result[at++] = value;
    }
  }
  return result;
}

// Find instruction uses, including through constant pointer expressions.
void constantUses(const Value &v, SmallPtrSetImpl<const Value *> &seen,
                  bool &used, bool &conditional) {
  if (!seen.insert(&v).second)
    return;
  for (const User *u : v.users()) {
    if (const auto *inst = dyn_cast<Instruction>(u)) {
      used = true;
      if (const auto *call = dyn_cast<CallBase>(inst))
        if (const auto *callee = call->getCalledFunction())
          conditional |= callee->getName() == "air.is_function_constant_defined";
    } else if (isa<Constant>(u)) {
      constantUses(*u, seen, used, conditional);
    }
  }
}

std::string constantTable(Module &module) {
  auto *group = module.getNamedMetadata("air.function_constants");
  if (!group)
    return {};
  unsigned count = 0;
  std::string content;
  SmallVector<MDNode *, 8> live;
  for (auto *node : group->operands()) {
    if (node->getNumOperands() < 4)
      fail("invalid function constant descriptor");
    auto *ref = dyn_cast_or_null<ValueAsMetadata>(node->getOperand(0));
    if (!ref)
      continue;
    bool used = false, conditional = false;
    SmallPtrSet<const Value *, 8> seen;
    constantUses(*ref->getValue(), seen, used, conditional);
    if (!used)
      continue;
    bool required = node->getNumOperands() == 5 ? number(*node, 4) != 0 : !conditional;
    uint64_t slot = number(*node, 3);
    if (slot > UINT16_MAX || ++count > UINT16_MAX)
      fail("function constant index or count is too large");
    cstring(content, text(node->getOperand(2)));
    integer(content, metalType(text(node->getOperand(1))), 1);
    integer(content, slot, 2);
    integer(content, required, 1);
    if (required && node->getNumOperands() == 4) {
      SmallVector<Metadata *, 5> ops(node->op_begin(), node->op_end());
      ops.push_back(ConstantAsMetadata::get(ConstantInt::getTrue(module.getContext())));
      node = MDNode::get(module.getContext(), ops);
    }
    live.push_back(node);
  }
  if (live.empty())
    group->eraseFromParent();
  else {
    group->clearOperands();
    for (auto *node : live)
      group->addOperand(node);
  }
  std::string result;
  if (count) {
    integer(result, count, 2);
    result += content;
  }
  return result;
}

std::string publicAttributes(const MDNode &entry) {
  const MDNode &inputs = child(entry, 2);
  std::set<unsigned> slots;
  std::string names, types;
  for (unsigned i = 0; i < inputs.getNumOperands(); ++i) {
    const auto &arg = child(inputs, i);
    if (field(arg, "air.vertex_input") < 0 && field(arg, "air.stage_in") < 0)
      continue;
    int location = field(arg, "air.location_index");
    if (location < 0 || number(arg, location + 2) != 1)
      fail("invalid vertex attribute descriptor");
    auto slot = number(arg, location + 1);
    if (slot >= 31 || !slots.insert(slot).second)
      fail("duplicate or invalid vertex attribute location");
    cstring(names, stringField(arg, "air.arg_name"));
    integer(names, slot | (field(arg, "air.arg_unused") < 0 ? 0x8000 : 0), 2);
    integer(types, metalType(stringField(arg, "air.arg_type_name")), 1);
  }
  std::string result;
  if (!slots.empty()) {
    std::string count;
    integer(count, slots.size(), 2);
    tag(result, "VATT", count + names);
    tag(result, "VATY", count + types);
  }
  return result;
}

std::string wrapped(StringRef bytes) {
  if (bytes.size() >= 20 && support::endian::read32le(bytes.data()) == 0x0b17c0de) {
    auto offset = support::endian::read32le(bytes.data() + 8);
    auto count = support::endian::read32le(bytes.data() + 12);
    if (support::endian::read32le(bytes.data() + 4) || offset > bytes.size() ||
        count > bytes.size() - offset)
      fail("invalid AIR bitcode wrapper");
    bytes = bytes.substr(offset, count);
  }
  if (!bytes.startswith("BC\xc0\xde"))
    fail("expected LLVM bitcode");
  std::string result;
  for (uint32_t v : {0x0b17c0deU, 0U, 20U, uint32_t(bytes.size()), UINT32_MAX})
    integer(result, v, 4);
  result += bytes.str();
  result.resize(alignTo(result.size(), 16), '\0');
  return result;
}

class Library {
  std::string info, pub, priv, code;
  unsigned count = 0;

public:
  void append(Module &module, const Entry &entry, const Versions &vers, StringRef original) {
    std::string constants = constantTable(module);
    auto *group = module.getNamedMetadata((Twine("air.") + entry.stage->name).str());
    std::string attributes;
    if (entry.stage->tag == 0 || entry.stage->tag == 2)
      attributes = publicAttributes(*group->getOperand(0));
    if (!constants.empty())
      tag(attributes, "CNST", constants);
    SmallVector<char, 0> serialized;
    if (original.empty()) {
      raw_svector_ostream os(serialized);
      WriteBitcodeToFile(module, os);
      original = StringRef(serialized.data(), serialized.size());
    }
    std::string binary = wrapped(original);
    SHA256 sha;
    sha.update(binary);
    std::string name, offsets, sizes, version, tags;
    cstring(name, entry.name);
    tag(tags, "NAME", name);
    tag(tags, "TYPE", StringRef(reinterpret_cast<const char *>(&entry.stage->tag), 1));
    tag(tags, "HASH", sha.final());
    for (auto offset : {pub.size(), priv.size(), code.size()})
      integer(offsets, offset, 8);
    tag(tags, "OFFT", offsets);
    for (auto v : vers)
      integer(version, v, 2);
    tag(tags, "VERS", version);
    integer(sizes, binary.size(), 8);
    tag(tags, "MDSZ", sizes);
    record(info, tags);
    record(pub, attributes);
    record(priv, "");
    code += binary;
    ++count;
  }

  std::string finish(StringRef target) {
    Regex pattern("^air64(_v[0-9]+)?-apple-(macosx|ios)([0-9]+)(\\.([0-9]+))?(\\.[0-9]+)?(-simulator)?$");
    SmallVector<StringRef, 8> match;
    if (!pattern.match(target, &match))
      fail("unsupported AIR deployment target " + target);
    bool mac = match[2] == "macosx";
    unsigned major = 0, minor = 0;
    if (match[3].getAsInteger(10, major) || (!match[5].empty() && match[5].getAsInteger(10, minor)) ||
        major > UINT16_MAX || minor > UINT16_MAX)
      fail("invalid AIR deployment version");
    std::string result = "MTLB", table;
    integer(table, count, 4);
    table += info + "ENDT";
    uint64_t a = 88, b = a + table.size(), c = b + pub.size(), d = c + priv.size();
    integer(result, mac ? 0x8001 : 1, 2);
    integer(result, 2, 2);
    integer(result, 6, 2);
    integer(result, 0, 1);
    integer(result, mac ? 0x81 : match[7].empty() ? 0x82 : 0x87, 1);
    integer(result, major, 2);
    integer(result, minor, 2);
    for (uint64_t value : {d + code.size(), a, uint64_t(info.size()), b, uint64_t(pub.size()),
                           c, uint64_t(priv.size()), d, uint64_t(code.size())})
      integer(result, value, 8);
    return result + table + pub + priv + code;
  }
};

std::set<std::string> unresolved(const Module &module) {
  std::set<std::string> names;
  auto inspect = [&](const GlobalValue &v) {
    if (v.isDeclaration() && !v.getName().startswith("air.") && !v.getName().startswith("llvm."))
      names.insert(v.getName().str());
  };
  for (const auto &f : module) inspect(f);
  for (const auto &g : module.globals()) inspect(g);
  return names;
}

struct Input {
  std::unique_ptr<MemoryBuffer> file;
  std::unique_ptr<Module> module;
  std::vector<Entry> stages;
  Versions vers;
};

// Clang 14 marks dynamically initialized program constants invariant by
// casting their address to AS0. Once a stage is isolated, an unused marker
// must not keep an otherwise unreachable initializer and its constants live.
void pruneConstantInitializers(Module &module) {
  SmallVector<Instruction *, 8> markers;
  for (Function &fn : module) {
    if (fn.getIntrinsicID() != Intrinsic::invariant_start)
      continue;
    for (User *user : fn.users()) {
      auto *call = dyn_cast<IntrinsicInst>(user);
      if (!call || !call->use_empty())
        continue;
      Value *address = call->getArgOperand(1)->stripPointerCasts();
      auto *toPointer = dyn_cast<ConstantExpr>(address);
      if (toPointer && toPointer->getOpcode() == Instruction::IntToPtr) {
        auto *toInteger = dyn_cast<ConstantExpr>(toPointer->getOperand(0));
        if (toInteger && toInteger->getOpcode() == Instruction::PtrToInt)
          address = toInteger->getOperand(0)->stripPointerCasts();
      }
      auto *global = dyn_cast<GlobalVariable>(address);
      if (global && global->getAddressSpace() == 2 && global->hasLocalLinkage())
        markers.push_back(call);
    }
  }
  for (auto *marker : markers)
    marker->eraseFromParent();
}

void isolate(Module &module, StringRef name) {
  for (const Stage &stage : stages) {
    auto *group = module.getNamedMetadata((Twine("air.") + stage.name).str());
    if (!group)
      continue;
    MDNode *keep = nullptr;
    for (auto *node : group->operands())
      if (entryFunction(*node).getName() == name)
        keep = node;
    if (!keep)
      group->eraseFromParent();
    else {
      group->clearOperands();
      group->addOperand(keep);
    }
  }
  SmallPtrSet<const GlobalValue *, 8> retained;
  SmallPtrSet<Metadata *, 16> visited;
  SmallVector<Metadata *, 16> pending;
  if (auto *visible = module.getNamedMetadata("air.visible"))
    pending.append(visible->op_begin(), visible->op_end());
  while (!pending.empty()) {
    auto *value = pending.pop_back_val();
    if (!value || !visited.insert(value).second)
      continue;
    if (auto *global = mdconst::dyn_extract<GlobalValue>(value))
      retained.insert(global);
    else if (auto *node = dyn_cast<MDNode>(value))
      for (const auto &operand : node->operands())
        pending.push_back(operand.get());
  }
  internalizeModule(module, [&](const GlobalValue &v) { return v.getName() == name || retained.count(&v); });
  legacy::PassManager pm;
  if (module.getNamedMetadata("air.function_constants")) {
    pruneConstantInitializers(module);
    pm.add(createGlobalOptimizerPass());
  }
  pm.add(createGlobalDCEPass());
  pm.add(createStripDeadPrototypesPass());
  pm.run(module);
}
} // namespace

int main(int argc, char **argv) {
  LLVMContext context;
  std::vector<Input> inputs;
  std::string target, output, expected;
  StringSet<> names;
  for (int i = 1; i < argc; ++i) {
    StringRef arg(argv[i]);
    if (arg == "-o" || arg == "-target") {
      if (++i == argc) fail("missing value for " + arg);
      (arg == "-o" ? output : expected) = argv[i];
      continue;
    }
    auto buffer = MemoryBuffer::getFile(arg);
    if (!buffer) fail(arg + ": " + buffer.getError().message());
    auto module = take(parseBitcodeFile((*buffer)->getMemBufferRef(), context));
    auto vers = versions(*module);
    if (inputs.empty())
      target = module->getTargetTriple();
    else if (target != module->getTargetTriple() || vers[0] != inputs[0].vers[0] || vers[1] != inputs[0].vers[1])
      fail("cannot link AIR modules for different deployment targets");
    auto stages = entries(*module);
    for (const auto &stage : stages)
      if (!names.insert(stage.name).second)
        fail("duplicate Metal function '" + stage.name + "'");
    inputs.push_back({std::move(*buffer), std::move(module), std::move(stages), vers});
  }
  if (inputs.empty() || output.empty()) fail("expected AIR inputs and -o output");
  if (!expected.empty() && expected != target) fail("Metal link target disagrees with AIR input");
  std::unique_ptr<Module> definitions;
  if (inputs.size() > 1 || !unresolved(*inputs[0].module).empty()) {
    definitions = std::make_unique<Module>("definitions", context);
    for (const auto &input : inputs) {
      auto donor = CloneModule(*input.module);
      for (auto i = donor->named_metadata_begin(); i != donor->named_metadata_end();) {
        auto &node = *i++;
        if (node.getName().startswith("air.")) node.eraseFromParent();
      }
      if (Linker::linkModules(*definitions, std::move(donor))) fail("cannot merge AIR definitions");
    }
    auto missing = unresolved(*definitions);
    if (!missing.empty()) fail("unresolved Metal symbols: " + join(missing, ", "));
  }
  Library library;
  for (auto &input : inputs) {
    bool import = !unresolved(*input.module).empty();
    if (import && Linker::linkModules(*input.module, CloneModule(*definitions), Linker::Flags::LinkOnlyNeeded))
      fail("cannot resolve AIR dependencies");
    if (import && !unresolved(*input.module).empty()) fail("unresolved Metal symbols after linking");
    for (const auto &entry : input.stages) {
      if (input.stages.size() == 1 && !input.module->getNamedMetadata("air.function_constants")) {
        library.append(*input.module, entry, input.vers, import ? StringRef() : input.file->getBuffer());
      } else {
        auto stage = CloneModule(*input.module);
        isolate(*stage, entry.name);
        library.append(*stage, entry, input.vers, {});
      }
    }
  }
  auto bytes = library.finish(target);
  if (auto error = writeFileAtomically(output + ".tmp-%%%%%%", output, bytes))
    fail(toString(std::move(error)));
}
