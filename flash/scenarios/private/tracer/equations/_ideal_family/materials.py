from .spec import MaterialSpec

VTI_MATERIALS = {
    "cham": MaterialSpec("cham", 4.002602, 2.0, 1.0e-6, "He-BADGER-TOPS-Final.cn4"),
    "shld": MaterialSpec("shld", 50.9415, 23.0, 6.11, "V-BADGER-TOPS.cn4"),
    "samp": MaterialSpec("samp", 6.509, 3.5, 1.0, "CH-QC-1-001.cn4"),
    "targ": MaterialSpec("targ", 47.867, 22.0, 4.54, "Ti-BADGER-TOPS.cn4"),
}
