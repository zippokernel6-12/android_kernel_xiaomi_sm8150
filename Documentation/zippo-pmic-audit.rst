Zippo PMIC audit
================

Reference: LineageOS/android_kernel_lenovo_sm8150 lineage-24.0,
arch/arm64/boot/dts/qcom/.

Regulators
----------

sm8150-regulator.dtsi blob f0912aaa0c5a9f4f76f07411d663eba827c5fc99:

* L14A: 1800000-1880000 uV, initial 1800000 uV.
* L8C: 1800000 uV.
* L9C: 2704000-2960000 uV. Lenovo common override blob
  4f1113be8d4cbc0d5beecb4ad382c9909c0f8e24 sets initial 2960000 uV.

Known consumers: touchscreen L9C/L14A, TFA9874 L8C. Audit all other
consumers and RPMh resource mappings before creating active rails.

Power and charging
------------------

Lenovo common pm8150b.dtsi blob 55fb4f5b275da6a83e54dcb0eccfe0024d558e83
and zippo pm8150b.dtsi blob c3eac4867f4640ab698378fd58174ac027435ca7:
USB ICL 3000000 uA, FCC 3600000 uA, FV 4420000 uV, FG cutoff 3400 mV,
empty 3000 mV. Thermal mitigation: 3600000, 2500000, 1500000, 900000,
600000, 300000 uA. These are downstream reference values, not approved
settings for the new driver. Do not copy disabled thermal zones.

6.12 common PM8150 PON exposes pon_pwrkey and pon_resin with interrupts
0:8:0 and 0:8:1. Both are disabled by default. Downstream common PM8150
blob f9b4667e6d353f5fb72704e11f1774e35edc0c23 uses the same interrupt
indices for power key and resin, but different reset bindings.
Raphael charger and FG nodes are board-local, not generic PM8150B nodes.
Do not include the Raphael board file or its battery profile.
PM8150L LPG bindings also differ; leave disabled pending LED audit.

No active regulator, charger, thermal or reset changes in this commit.
No build or hardware validation performed.
