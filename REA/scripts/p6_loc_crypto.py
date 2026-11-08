"""P6: 定位 pix-worker.exe 中 PixMemoryDecryptInplace 的实现与调用点。"""
import pefile, re, sys

PE = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"

pe = pefile.PE(PE, fast_load=True)
print("machine", hex(pe.FILE_HEADER.Machine), "sections", len(pe.sections))
for s in pe.sections:
    name = s.Name.decode("ascii", "replace").strip("\x00")
    print(f"{name:<10} va={hex(s.VirtualAddress):<10} vsize={s.Misc_VirtualSize:<12} raw={s.SizeOfRawData:<12}")

pe.parse_data_directories()
print("imports:")
if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
    for d in pe.DIRECTORY_ENTRY_IMPORT:
        print(" ", d.dll.decode("ascii", "replace"), len(d.imports))

print("exports:")
if hasattr(pe, "DIRECTORY_ENTRY_EXPORT"):
    for e in pe.DIRECTORY_ENTRY_EXPORT.symbols[:50]:
        print(" ", e.name, hex(e.address) if e.address else None)
else:
    print("  none")
