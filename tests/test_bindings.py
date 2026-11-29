"""Registration comparisons include stage attributes and callable definitions."""
import unittest
from bindings import registration


class StagePropertiesTests(unittest.TestCase):
    def test_stitching_type_references_and_kernel_attributes(self):
        ir = '''define i32 @addFive(i32 %x) { ret i32 %x }
define i32 @load(i8* %p) { ret i32 0 }
!air.visible = !{!0}
!0 = !{i32 (i32)* @addFive, !1, !1, !2, !"example"}
!1 = !{}
!2 = !{!"air.stitching_type", null, i32 (i8*)* @load, !3}
!3 = !{!"air.vector_type", i32 16, i32 16, null, !4, i32 4}
!4 = !{!"air.float_type", i32 4, i32 4, null}
'''
        result = registration(ir, "addFive", full=True)
        kind, null, helper, vector = result["attributes"][0]
        self.assertEqual((kind, null), ("air.stitching_type", "null"))
        self.assertEqual(helper, {"functionType": "i32 (i8*)*", "defined": True})
        self.assertEqual(vector[-2], ["air.float_type", "i32 4", "i32 4", "null"])
        self.assertEqual(result["attributes"][1], "example")
        self.assertNotEqual(result, registration(ir.replace("define i32 @load", "declare i32 @load"),
                                                  "addFive", full=True))
        self.assertEqual(result, registration(ir.replace("@load", "@private_helper"), "addFive", full=True))
        self.assertNotEqual(result, registration(ir.replace(', !"example"', ''), "addFive", full=True))


if __name__ == "__main__":
    unittest.main()
