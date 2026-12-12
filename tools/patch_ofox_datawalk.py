#!/usr/bin/env python3
"""OrangeFox variant of patch_twrp_datawalk.py: make the /data size walk on-demand.

OrangeFox's bootable/recovery is a TWRP fork with different formatting in Update_Size()/refreshsizes(),
so the TWRP script's anchors do not match. Same idea: boot/decrypt use the filesystem's own used-size (statfs),
the exact walk runs only when the Backup page refreshes sizes or a backup starts.
usage: patch_ofox_datawalk.py <path to bootable/recovery>
Every anchor must match exactly once, otherwise nothing is written (exit 1).
"""
import sys, re, pathlib
root = pathlib.Path(sys.argv[1])
if "Full_Data_Walk" in (root / "partitions.hpp").read_text():
    print("already patched"); sys.exit(0)

files = {}   # path -> content; edits accumulate here and are written only if every anchor matched

def text(path):
    if path not in files:
        files[path] = (root / path).read_text()
    return files[path]

def rsub(path, pattern, repl, flags=0):
    new, n = re.subn(pattern, repl, text(path), flags=flags)
    if n != 1:
        sys.exit(f"anchor mismatch in {path}: found {n}x (wanted 1):\n{pattern}")
    files[path] = new

rsub("partitions.hpp", r"(\n[ \t]*)(bool Update_Size\(bool Display_Error\);)",
     r"\1static bool Full_Data_Walk;   // exact /data walk only on demand (lake)\1\2")
rsub("partition.cpp", r"(\nbool TWPartition::Update_Size\(bool Display_Error\) \{)",
     r"\nbool TWPartition::Full_Data_Walk = false;\n\1")
# /data (Has_Data_Media) branch: keep the statfs Used, walk only on demand
rsub("partition.cpp",
     r"(\} else \{\n)([ \t]*)Used = backup_exclusions\.Get_Folder_Size\(Mount_Point\);\n([ \t]*Backup_Size = Used;\n[ \t]*int bak)",
     r"\1\2if (Full_Data_Walk)\n\2\tUsed = backup_exclusions.Get_Folder_Size(Mount_Point);\n\3")
# /storage branch: same
rsub("partition.cpp",
     r"(\) \{\n)([ \t]*)Used = backup_exclusions\.Get_Folder_Size\(Mount_Point\);\n([ \t]*Backup_Size = Used;\n)",
     r"\1\2if (Full_Data_Walk)\n\2\tUsed = backup_exclusions.Get_Folder_Size(Mount_Point);\n\3")
# GUI "refreshsizes" (Backup page) -> exact walk
rsub("gui/action.cpp",
     r"(int GUIAction::refreshsizes\(std::string arg __unused\)\n\{.*?)\n([ \t]*)else\n[ \t]*PartitionManager\.Update_System_Details\(\);",
     r"\1\n\2else {\n\2\tTWPartition::Full_Data_Walk = true;\n\2\tPartitionManager.Update_System_Details();\n\2\tTWPartition::Full_Data_Walk = false;\n\2}",
     re.S)
# Run_Backup -> exact walk before a backup starts
s = text("partitionmanager.cpp")
i = s.find("int TWPartitionManager::Run_Backup(bool adbbackup) {")
j = s.find("\tUpdate_System_Details();", i)
if i < 0 or j < 0 or j - i > 2500: sys.exit("anchor mismatch: Run_Backup")
files["partitionmanager.cpp"] = (s[:j] + "\tTWPartition::Full_Data_Walk = true;\n\tUpdate_System_Details();\n\tTWPartition::Full_Data_Walk = false;"
                                 + s[j + len("\tUpdate_System_Details();"):])

for path, content in files.items():
    (root / path).write_text(content)
print("patched: /data walk is now on-demand (OrangeFox)")
