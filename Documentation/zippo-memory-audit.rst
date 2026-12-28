Zippo static reserved-memory audit
==================================

Reviewed draft d8e91627a6011f3c0022e486225398ef6b360518 against
sm8150.dtsi blob 75f30900f8781e12b23d647c9baf3aff68ed2be1.
Compared with LineageOS/android_kernel_lenovo_sm8150 lineage-24.0
sm8150.dtsi blob c01954ec14cefc7461c12e390904b60595ff07f5.

A text-level extraction of fixed reserved-memory reg entries, applying
explicit deletions and the ADSP size override, found 24 ranges and no
pairwise overlaps. A text-level check found no references in the base
DTSI to deleted labels that were not recreated in the draft.
These checks are not a preprocessor, dtc or schema validation.

Open issues
-----------

* Downstream RMTFS uses qcom,sharedmem-uio with a 2 MiB size and guard
  memory. Its actual allocated physical address is not established.
  Do not reuse the Raphael fixed address 0xdf000000 without evidence.
* The XBL/AOP reservation differs between downstream and 6.12. The
  draft preserves 6.12 nodes and reserves the gap; firmware validation
  is still required.
* Verify the downstream merged DTB/DTBO and bootloader memory map,
  including dynamic allocations and firmware carveouts.
* Keep the draft outside the default build list until compile checks.
* No boot or flash testing is authorized by this audit.
