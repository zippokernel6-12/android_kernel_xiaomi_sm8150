/* SPDX-License-Identifier: GPL-2.0 WITH Linux-syscall-note */
#ifndef _UAPI_LINUX_GOODIX_FP_H
#define _UAPI_LINUX_GOODIX_FP_H

#include <linux/ioctl.h>
#include <linux/types.h>

/* Fixed-width equivalents of the Lenovo Goodix TEE companion ABI. */
#define GOODIX_FP_IOC_MAGIC 'g'
#define GOODIX_FP_NETLINK 25
#define GOODIX_FP_EVENT_IRQ 1
#define GOODIX_FP_EVENT_BLANK 2
#define GOODIX_FP_EVENT_UNBLANK 3
#define GOODIX_FP_EVENT_SIZE 32

struct goodix_fp_key {
	__u32 key;
	__u32 value;
};

struct goodix_fp_chip_info {
	__u8 vendor_id;
	__u8 mode;
	__u8 operation;
	__u8 reserved[5];
};

#define GOODIX_FP_INIT		_IOR(GOODIX_FP_IOC_MAGIC, 0, __u8)
#define GOODIX_FP_EXIT		_IO(GOODIX_FP_IOC_MAGIC, 1)
#define GOODIX_FP_RESET		_IO(GOODIX_FP_IOC_MAGIC, 2)
#define GOODIX_FP_ENABLE_IRQ	_IO(GOODIX_FP_IOC_MAGIC, 3)
#define GOODIX_FP_DISABLE_IRQ	_IO(GOODIX_FP_IOC_MAGIC, 4)
#define GOODIX_FP_ENABLE_SPI_CLK _IOW(GOODIX_FP_IOC_MAGIC, 5, __u32)
#define GOODIX_FP_DISABLE_SPI_CLK _IO(GOODIX_FP_IOC_MAGIC, 6)
#define GOODIX_FP_ENABLE_POWER	_IO(GOODIX_FP_IOC_MAGIC, 7)
#define GOODIX_FP_DISABLE_POWER	_IO(GOODIX_FP_IOC_MAGIC, 8)
#define GOODIX_FP_INPUT_KEY	_IOW(GOODIX_FP_IOC_MAGIC, 9, struct goodix_fp_key)
#define GOODIX_FP_SLEEP		_IO(GOODIX_FP_IOC_MAGIC, 10)
#define GOODIX_FP_GET_FW_INFO	_IOR(GOODIX_FP_IOC_MAGIC, 11, __u8)
#define GOODIX_FP_REMOVE	_IO(GOODIX_FP_IOC_MAGIC, 12)
#define GOODIX_FP_CHIP_INFO	_IOW(GOODIX_FP_IOC_MAGIC, 13, struct goodix_fp_chip_info)
#define GOODIX_FP_NAV		_IOW(GOODIX_FP_IOC_MAGIC, 14, __u32)

#endif /* _UAPI_LINUX_GOODIX_FP_H */
