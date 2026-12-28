# Lenovo Z6 Pro (zippo): experimental Linux 6.12 bring-up

**Do not boot or flash the current experimental artifacts.** A successful
Image/DTB compilation does not establish hardware or Android compatibility.

## Boot image contract from the existing LineageOS device tree

References (pinned source revisions):

- [Zippo BoardConfig.mk](https://github.com/LineageOS/android_device_lenovo_zippo/blob/e641870ae711cc18fbaac7403a55ebfb47b777a9/BoardConfig.mk)
- [SM8150 common BoardConfigCommon.mk](https://github.com/LineageOS/android_device_lenovo_sm8150-common/blob/ad80a6f5272d843ced8c4cd734b35e2ea3a28cac/BoardConfigCommon.mk)
- [Android v1 boot header structure](https://github.com/aosp-mirror/platform_system_core/blob/android-10.0.0_r47/mkbootimg/include/bootimg/bootimg.h)

| Setting | Downstream value |
| --- | --- |
| Boot header | 1 |
| Kernel payload name | Image-dtb |
| Page size | 4096 |
| Kernel base | 0x00000000 |
| Tags offset | 0x00000100 |
| Ramdisk offset | 0x01000000 |
| Boot partition | 100663296 bytes (96 MiB) |
| Separate DTBO | yes |
| DTBO partition | 25165824 bytes (24 MiB) |
| AVB | enabled |

These are build configuration values, not measurements of a particular device's
installed boot image. In particular the actual kernel load address, ramdisk,
appended DTB layout, bootloader selection rules, DTBO contents and AVB state
remain unverified. Header v1 does not have the dedicated DTB fields of v2.
Do not concatenate the experimental DTB with Image or reuse the stock DTBO
without establishing compatibility between them.

## Read-only inspection of an original boot image

On a development machine, the following helper reads an already obtained
original Zippo boot image and prints JSON metadata. It does not write or unpack
the image, access the device, or generate a new boot image.

    python3 scripts/zippo/inspect_boot_header.py /path/to/original/boot.img

It is intentionally limited to header v1 and checks declared payload bounds,
page size and the configured boot partition size. It reports the kernel magic
and the presence of AVB footer magic, which is not signature verification.
It does not identify an appended DTB or validate the ramdisk/DTBO/AVB content.

## Remaining prerequisites before any start attempt

- Obtain the original boot and DTBO images for the actual installed ROM and
  verify their layout and board selection data; preserve original backups.
- Compare the original reserved memory and final DTB, including any overlays.
- Confirm the PMIC/RPMh supply topology, firmware ownership and UFS enablement.
- Verify charger and USB-C ownership, role switching and VBUS behavior.
- Confirm a reliable recovery path and available logging. The downstream
  command line uses `earlycon=msm_geni_serial,0xa90000`; physical UART access
  and operation with the 6.12 driver are not yet established. Ramoops is
  prepared but persistence across reboot has not been tested.
- Check Android vendor module/ABI, boot ramdisk and verified-boot compatibility.

The CI output is deliberately limited to experimental Image and DTB plus
diagnostics and checksums; it is not an Android boot image.
