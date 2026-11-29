// Finish a module whose entry points and AIR ABI were lowered by Metal Clang.
#include "llvm/ADT/DenseMap.h"
#include "llvm/ADT/SmallPtrSet.h"
#include "llvm/ADT/STLExtras.h"
#include "llvm/ADT/Triple.h"
#include "llvm/Bitcode/BitcodeWriter.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/Instructions.h"
#include "llvm/IR/IRBuilder.h"
#include "llvm/IR/LegacyPassManager.h"
#include "llvm/IR/Module.h"
#include "llvm/IR/TrackingMDRef.h"
#include "llvm/IR/Verifier.h"
#include "llvm/IRReader/IRReader.h"
#include "llvm/Analysis/TargetTransformInfo.h"
#include "llvm/InitializePasses.h"
#include "llvm/Pass.h"
#include "llvm/Support/SourceMgr.h"
#include "llvm/Support/raw_ostream.h"
#include "llvm/Transforms/Scalar.h"
#include <cstdlib>
#include <utility>

using namespace llvm;

namespace {
constexpr StringLiteral Layout =
    "e-p:64:64:64-i1:8:8-i8:8:8-i16:16:16-i32:32:32-i64:64:64-f32:32:32-f64:64:64-"
    "v16:16:16-v24:32:32-v32:32:32-v48:64:64-v64:64:64-v96:128:128-v128:128:128-"
    "v192:256:256-v256:256:256-v512:512:512-v1024:1024:1024-n8:16:32";

[[noreturn]] void fail(const Twine &why) {
  errs() << "metal-air: " << why << "\n";
  std::exit(1);
}

StringRef text(Metadata *value) {
  auto *s = dyn_cast_or_null<MDString>(value);
  return s ? s->getString() : StringRef();
}

MDNode *tuple(Metadata *value) {
  auto *node = dyn_cast_or_null<MDTuple>(value);
  if (!node)
    fail("invalid AIR registration tuple");
  return node;
}

// Earlier AIR versions carry buffer address spaces in the pointer types.
// Argument-buffer descriptions can refer back to a containing record.
class LegacyBuffers {
  DenseMap<MDNode *, TrackingMDNodeRef> nodes;

public:
  MDNode *convert(MDNode *source) {
    auto found = nodes.find(source);
    if (found != nodes.end())
      return found->second.get();
    auto &context = source->getContext();
    auto forward = MDTuple::getTemporary(context, {});
    nodes[source].reset(forward.get());
    SmallVector<Metadata *, 16> fields;
    StringRef kind = source->getNumOperands() > 1 ? text(source->getOperand(1)) : StringRef();
    for (unsigned i = 0; i < source->getNumOperands(); ++i) {
      Metadata *value = source->getOperand(i);
      if ((kind == "air.buffer" || kind == "air.indirect_buffer") && text(value) == "air.address_space") {
        if (++i >= source->getNumOperands() || !mdconst::dyn_extract<ConstantInt>(source->getOperand(i)))
          fail("invalid buffer address space");
        continue;
      }
      auto *child = dyn_cast_or_null<MDTuple>(value);
      fields.push_back(child ? convert(child) : value);
    }
    auto *result = MDTuple::get(context, fields);
    forward->replaceAllUsesWith(result);
    nodes[source].reset(result);
    return result;
  }

  void resolve() {
    for (auto &entry : nodes)
      if (!entry.second->isResolved())
        entry.second->resolveCycles();
  }
};

void checkFragmentBuiltins(Function &entry, StringRef kind) {
  if (kind == "fragment" || kind == "visible")
    return;
  SmallPtrSet<Function *, 16> seen;
  SmallVector<Function *, 8> pending{&entry};
  while (!pending.empty()) {
    auto *function = pending.pop_back_val();
    if (!seen.insert(function).second)
      continue;
    StringRef name = function->getName();
    if (name.startswith("air.dfdx.") || name.startswith("air.dfdy.") || name.startswith("air.fwidth."))
      fail(kind + " function '" + entry.getName() + "' uses unsupported derivative " + name.split('.').second.split('.').first);
    if (name == "air.discard_fragment" || name.startswith("air.get_sample_position."))
      fail(kind + " function '" + entry.getName() + "' uses unsupported builtin functions: " + name.split('.').second.split('.').first);
    for (auto &block : *function)
      for (auto &inst : block)
        if (auto *call = dyn_cast<CallBase>(&inst))
          if (auto *callee = call->getCalledFunction())
            pending.push_back(callee);
  }
}

// A by-value metal::array of resources crosses a stage boundary as a byval
// array of raw handles. Within the shader each C++ element wraps a handle.
Function *lowerResourceArrays(Function &source, MDNode &entry) {
  auto original = source.getFunctionType()->params();
  SmallVector<Type *, 8> parameters(original.begin(), original.end());
  SmallVector<std::pair<unsigned, ArrayType *>, 2> arrays;
  for (auto &operand : tuple(entry.getOperand(2))->operands()) {
    auto *arg = tuple(operand);
    if (arg->getNumOperands() < 2)
      continue;
    StringRef role = text(arg->getOperand(1));
    if (role != "air.texture" && role != "air.sampler")
      continue;
    unsigned width = 0;
    bool array = false;
    for (unsigned i = 2; i + 1 < arg->getNumOperands(); ++i) {
      if (text(arg->getOperand(i)) == "air.arg_type_name")
        array = text(arg->getOperand(i + 1)).startswith("array<");
      if (text(arg->getOperand(i)) == "air.location_index" && i + 2 < arg->getNumOperands())
        width = mdconst::extract<ConstantInt>(arg->getOperand(i + 2))->getZExtValue();
    }
    if (!array)
      continue;
    unsigned index = mdconst::extract<ConstantInt>(arg->getOperand(0))->getZExtValue();
    if (index >= parameters.size() || !parameters[index]->isPointerTy())
      fail("invalid resource-array argument");
    auto *ptr = cast<PointerType>(parameters[index]);
    auto *wrapper = dyn_cast<StructType>(ptr->getPointerElementType());
    auto *elements = wrapper && wrapper->getNumElements() == 1 ?
                     dyn_cast<ArrayType>(wrapper->getElementType(0)) : nullptr;
    auto *resource = elements ? dyn_cast<StructType>(elements->getElementType()) : nullptr;
    if (!resource || elements->getNumElements() != width || resource->getNumElements() != 1 ||
        !resource->getElementType(0)->isPointerTy())
      fail("invalid storage for an array of Metal resource handles");
    auto *raw = ArrayType::get(resource->getElementType(0), width);
    parameters[index] = raw->getPointerTo(ptr->getAddressSpace());
    arrays.push_back({index, raw});
  }
  if (arrays.empty())
    return &source;

  auto *type = FunctionType::get(source.getReturnType(), parameters, false);
  auto *replacement = Function::Create(type, source.getLinkage(), "", source.getParent());
  replacement->copyAttributesFrom(&source);
  replacement->copyMetadata(&source, 0);
  replacement->takeName(&source);
  for (const auto &array : arrays) {
    replacement->removeParamAttr(array.first, Attribute::ByVal);
    replacement->addParamAttr(array.first, Attribute::getWithByValType(source.getContext(), array.second));
  }
  replacement->getBasicBlockList().splice(replacement->begin(), source.getBasicBlockList());
  IRBuilder<> builder(&*replacement->getEntryBlock().getFirstInsertionPt());
  for (auto &old : source.args()) {
    auto *next = replacement->getArg(old.getArgNo());
    next->takeName(&old);
    if (!old.use_empty())
      old.replaceAllUsesWith(builder.CreateBitCast(next, old.getType()));
  }
  entry.replaceOperandWith(0, ValueAsMetadata::get(replacement));
  source.replaceAllUsesWith(ConstantExpr::getBitCast(replacement, source.getType()));
  source.eraseFromParent();
  return replacement;
}

void finishEntries(Module &module, unsigned level) {
  auto &ctx = module.getContext();
  LegacyBuffers legacy;
  for (StringRef kind : {"vertex", "fragment", "kernel", "visible", "intersection", "mesh", "object"}) {
    auto *group = module.getNamedMetadata(("air." + kind).str());
    if (!group)
      continue;
    for (unsigned i = 0; i < group->getNumOperands(); ++i) {
      MDNode *entry = group->getOperand(i);
      auto *fn = entry->getNumOperands() >= 3 ? mdconst::dyn_extract<Function>(entry->getOperand(0)) : nullptr;
      if (!fn || fn->isDeclaration() || !fn->getMetadata(kind == "kernel" ? "sweetpad.metal.kernel" : "sweetpad.metal.graphics"))
        fail("missing native definition for " + kind + " registration");
      fn = lowerResourceArrays(*fn, *entry);
      entry = group->getOperand(i);
      checkFragmentBuiltins(*fn, kind);
      SmallVector<Metadata *, 8> inputs;
      for (auto &operand : tuple(entry->getOperand(2))->operands()) {
        MDNode *arg = tuple(operand);
        if (level == 4)
          arg = legacy.convert(arg);
        auto *index = arg->getNumOperands() >= 2 ? mdconst::dyn_extract<ConstantInt>(arg->getOperand(0)) : nullptr;
        if (!index || index->getZExtValue() >= fn->arg_size())
          fail("invalid argument slot for " + fn->getName());
        StringRef role = text(arg->getOperand(1));
        bool track = role == "air.buffer" || role == "air.indirect_buffer" || role == "air.texture" ||
                     role == "air.sampler" || role == "air.payload" || role == "air.mesh" ||
                     role == "air.mesh_grid_properties" || role == "air.vertex_input" || role == "air.stage_in" ||
                     role == "air.position" || role == "air.fragment_input" || role == "air.vertex_id" ||
                     role == "air.thread_position_in_grid" || role == "air.thread_index_in_simdgroup" ||
                     role == "air.threads_per_simdgroup" || role == "air.thread_position_in_threadgroup" ||
                     role == "air.threadgroup_position_in_grid" || role == "air.threadgroups_per_grid" ||
                     role == "air.threads_per_threadgroup" || role == "air.thread_index_in_threadgroup" ||
                     role == "air.stage_in_grid_size" || role == "air.stage_in_grid_origin" ||
                     role == "air.sample_id" || role == "air.sample_mask_in" || role == "air.front_facing" ||
                     role == "air.point_coord" || role == "air.primitive_id" || role == "air.instance_id" ||
                     role == "air.base_instance" || role == "air.base_vertex" ||
                     role == "air.render_target";
        if (track && fn->getArg(index->getZExtValue())->use_empty() &&
            none_of(arg->operands(), [](auto &field) { return text(field) == "air.arg_unused"; })) {
          SmallVector<Metadata *, 16> fields(arg->op_begin(), arg->op_end());
          fields.push_back(MDString::get(ctx, "air.arg_unused"));
          arg = MDTuple::get(ctx, fields);
        }
        inputs.push_back(arg);
      }
      SmallVector<Metadata *, 4> fields(entry->op_begin(), entry->op_end());
      fields[2] = MDTuple::get(ctx, inputs);
      group->setOperand(i, MDTuple::get(ctx, fields));
    }
  }
  legacy.resolve();
}

void finishFunctions(Module &module) {
  if (!module.getNamedMetadata("sweetpad.metal.native_stages"))
    fail("--native-only requires a Clang build with complete stage reporting");
  for (Function &fn : module) {
    if (fn.getMetadata("sweetpad.metal.unregistered"))
      fail("native Clang could not emit the complete Metal stage interface for '" + fn.getName() + "'");
    if (fn.getCallingConv() == CallingConv::SPIR_FUNC)
      fn.setCallingConv(CallingConv::C);
    for (BasicBlock &block : fn)
      for (Instruction &inst : block)
        if (auto *call = dyn_cast<CallBase>(&inst))
          if (call->getCallingConv() == CallingConv::SPIR_FUNC)
            call->setCallingConv(CallingConv::C);
  }
}

void moveConstantTables(Module &module) {
  SmallVector<GlobalVariable *, 8> tables;
  for (auto &global : module.globals())
    if (!global.getAddressSpace() && global.hasLocalLinkage() && global.isConstant() && global.hasInitializer())
      tables.push_back(&global);
  if (tables.empty())
    return;
  for (auto *global : tables) {
    auto *constant = new GlobalVariable(module, global->getValueType(), true, global->getLinkage(),
        global->getInitializer(), "", global, global->getThreadLocalMode(), 2, global->isExternallyInitialized());
    constant->copyAttributesFrom(global);
    constant->takeName(global);
    global->replaceAllUsesWith(ConstantExpr::getAddrSpaceCast(constant, global->getType()));
    global->eraseFromParent();
  }
  auto &registry = *PassRegistry::getPassRegistry();
  initializeInferAddressSpacesPass(registry);
  legacy::PassManager passes;
  passes.add(createTargetTransformInfoWrapperPass(TargetIRAnalysis()));
  passes.add(createInferAddressSpacesPass(0));
  passes.run(module);
}
} // namespace

int main(int argc, char **argv) {
  if (argc != 5)
    fail("usage: metal-air <AIR target triple> <MSL version> <fast|safe> <optimized bitcode>");
  Triple target(argv[1]);
  StringRef arch = target.getArchName();
  unsigned level, major, minor;
  auto language = StringRef(argv[2]).split('.');
  StringRef math = argv[3];
  if (!arch.consume_front("air64_v2") || arch.getAsInteger(10, level) || level < 4 || level > 9 ||
      !target.isOSDarwin() || language.first.getAsInteger(10, major) || language.second.getAsInteger(10, minor) ||
      (math != "safe" && math != "fast"))
    fail("invalid AIR target, language version or math mode");
  LLVMContext ctx;
  SMDiagnostic error;
  auto module = parseIRFile(argv[4], error, ctx);
  if (!module) {
    error.print("metal-air", errs());
    return 1;
  }
  finishFunctions(*module);
  moveConstantTables(*module);
  finishEntries(*module, level);
  auto integer = [&](unsigned n) -> Metadata * { return ConstantAsMetadata::get(ConstantInt::get(Type::getInt32Ty(ctx), n)); };
  auto string = [&](StringRef s) -> Metadata * { return MDString::get(ctx, s); };
  auto add = [&](StringRef group, ArrayRef<Metadata *> fields) {
    module->getOrInsertNamedMetadata(group)->addOperand(MDTuple::get(ctx, fields));
  };
  add("air.version", {integer(2), integer(level), integer(0)});
  add("air.language_version", {string("Metal"), integer(major), integer(minor), integer(0)});
  add("air.compile_options", {string("air.compile.framebuffer_fetch_enable")});
  if (math == "fast")
    add("air.compile_options", {string("air.compile.fast_math_enable")});
  if (level == 9 && target.isMacOSX())
    for (auto limit : {std::make_pair("device_buffers", 31U), {"constant_buffers", 31U}, {"threadgroup_buffers", 31U},
                       {"textures", 128U}, {"read_write_textures", 8U}, {"samplers", 16U}})
      module->addModuleFlag(Module::Max, (Twine("air.max_") + limit.first).str(), limit.second);
  module->setTargetTriple(target.str());
  module->setDataLayout(Layout);
  module->setSourceFileName("metal");
  if (verifyModule(*module, &errs()))
    return 1;
  // LLVM's Darwin writer emits the aligned AIR wrapper for this target.
  WriteBitcodeToFile(*module, outs());
  return 0;
}
