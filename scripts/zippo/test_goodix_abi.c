// SPDX-License-Identifier: GPL-2.0-only
/* Check the vendor ABI's fixed-width layouts and command numbers on the host. */
#include "../../include/uapi/linux/goodix_fp.h"

_Static_assert(sizeof(struct goodix_fp_key) == 8, "key layout");
_Static_assert(sizeof(struct goodix_fp_chip_info) == 8, "chip info layout");
_Static_assert(GOODIX_FP_NETLINK == 25, "protocol");
_Static_assert(GOODIX_FP_EVENT_SIZE == 32, "event payload size");
_Static_assert(GOODIX_FP_EVENT_IRQ == 1, "IRQ event");
_Static_assert(GOODIX_FP_EVENT_BLANK == 2, "blank event");
_Static_assert(GOODIX_FP_EVENT_UNBLANK == 3, "unblank event");
_Static_assert(GOODIX_FP_INIT == 0x80016700U, "INIT");
_Static_assert(GOODIX_FP_EXIT == 0x00006701U, "EXIT");
_Static_assert(GOODIX_FP_RESET == 0x00006702U, "RESET");
_Static_assert(GOODIX_FP_ENABLE_IRQ == 0x00006703U, "ENABLE_IRQ");
_Static_assert(GOODIX_FP_DISABLE_IRQ == 0x00006704U, "DISABLE_IRQ");
_Static_assert(GOODIX_FP_ENABLE_SPI_CLK == 0x40046705U, "ENABLE_SPI_CLK");
_Static_assert(GOODIX_FP_DISABLE_SPI_CLK == 0x00006706U, "DISABLE_SPI_CLK");
_Static_assert(GOODIX_FP_ENABLE_POWER == 0x00006707U, "ENABLE_POWER");
_Static_assert(GOODIX_FP_DISABLE_POWER == 0x00006708U, "DISABLE_POWER");
_Static_assert(GOODIX_FP_INPUT_KEY == 0x40086709U, "INPUT_KEY");
_Static_assert(GOODIX_FP_SLEEP == 0x0000670aU, "SLEEP");
_Static_assert(GOODIX_FP_GET_FW_INFO == 0x8001670bU, "GET_FW_INFO");
_Static_assert(GOODIX_FP_REMOVE == 0x0000670cU, "REMOVE");
_Static_assert(GOODIX_FP_CHIP_INFO == 0x4008670dU, "CHIP_INFO");
_Static_assert(GOODIX_FP_NAV == 0x4004670eU, "NAV");

int main(void)
{
	return 0;
}
