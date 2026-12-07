# HDS-03 — SoC Peripherals (`soc_peripherals`)

| Mục | Giá trị |
|---|---|
| Tài liệu | HDS_03_soc_peripherals |
| Phiên bản | 0.1 (draft) |
| Module | `soc_peripherals`, `periph_bus_wrap`, `udma_subsystem`, `apb_soc_ctrl`, `apb_gpio`, `apb_adv_timer`, `apb_timer_unit`, `soc_event_generator`, `apb_fll_if`, `apb_interrupt_cntrl` |
| Source | `pulp_soc` v3.0.1 `rtl/pulp_soc/soc_peripherals.sv`, `rtl/components/*`, `rtl/udma_subsystem/*`; IP `udma_core` v1.1.0, `apb_gpio`, `apb_interrupt_cntrl` v0.1.1 |
| Tài liệu cha | [HAS_pulp.md](HAS_pulp.md), [HDS_02](HDS_02_soc_domain.md) |

## 1. Overview

### 1.1 Mô tả
`soc_peripherals` chứa toàn bộ APB slave của SoC. Peripheral I/O tốc độ cao đi qua **uDMA** (micro-DMA): mỗi peripheral có kênh RX/TX tự động chuyển dữ liệu giữa I/O và L2, CPU không phải can thiệp từng byte. FC chỉ cấu hình địa chỉ, kích thước và nhận event khi xong.

### 1.2 Features
| # | Feature |
|---|---|
| F1 | APB node `periph_bus_wrap`: 11 slave (`NB_MASTER=11`), mỗi slave một vùng 4 KiB (trừ uDMA 8 KiB, EU 8 KiB, Debug 64 KiB) |
| F2 | uDMA: UART×1, QSPI×1, I2C×2, SDIO×1, I2S×1, CAM×1, Filter×1, HyperBus×1 (+8 channel), ext per (tùy chọn) |
| F3 | uDMA transfer size tối đa 1 MiB (`TRANS_SIZE=20`), địa chỉ L2 19 bit (`L2_ADDR_WIDTH=19`) |
| F4 | GPIO 32 pad (register hỗ trợ 64), interrupt theo mức/cạnh, cấu hình pad |
| F5 | `apb_adv_timer`: 4 timer PWM, output `timer_ch0..3` |
| F6 | `apb_timer_unit`: 2 × 32-bit hoặc 1 × 64-bit timer, compare IRQ |
| F7 | `soc_event_generator`: route event tới FC / Cluster / peripheral bằng mask 256-bit |
| F8 | `apb_soc_ctrl`: pad cfg, boot addr, cluster control, EOC (End Of Computation) status |

### 1.3 Limitations
- Slave `stdout` (`0x1A10_F000`) chỉ có trong simulation. Khi `SYNTHESIS`, `soc_peripherals.sv:291` gán `pready = 0`, nên **mọi truy cập tới vùng này sẽ treo APB bus**. Firmware chạy trên silicon/FPGA không được ghi vào stdout.
- `PADFUN*` không có tác dụng (xem HDS_01 L1).
- `PSLVERR` của uDMA luôn bằng 0.

## 2. Parameters
| Module | Parameter | Giá trị | Ghi chú |
|---|---|---|---|
| `udma_subsystem` | `L2_ADDR_WIDTH` | 19 | Word address (2 MiB) |
| | `TRANS_SIZE` | 20 | |
| | `N_SPI`, `N_UART`, `N_I2C` | 1, 1, 2 | Lấy từ `pulp` |
| | `N_I2S`, `N_CAM`, `N_SDIO`, `N_FILTER`, `N_HYPER`, `N_CH_HYPER` | 1, 1, 1, 1, 1, 8 | localparam |
| | `N_RX_CHANNELS` | `N_SPI+N_HYPER+N_SDIO+N_UART+N_I2C+N_I2S+N_CAM+N_EXT_PER+N_CH_HYPER` | |
| | `N_TX_CHANNELS` | `2·N_SPI+N_HYPER+N_SDIO+N_UART+2·N_I2C+N_I2S+N_EXT_PER+N_CH_HYPER` | SPI và I2C có thêm kênh CMD |
| `soc_peripherals` | `APB_ADDR_WIDTH` | 12 (per slave) | |
| `apb_soc_ctrl` | `JTAG_REG_SIZE` | 8 | |

## 3. Block diagram

![Sơ đồ khối SoC peripherals và uDMA](diagrams/hds03_soc_peripherals.svg)

*Nguồn: [diagrams/hds03_soc_peripherals.drawio](diagrams/hds03_soc_peripherals.drawio)*

## 4. APB address map (`rtl/includes/periph_bus_defines.sv`)

| Slave | Start | End | Module |
|---|---|---|---|
| FLL | `0x1A10_0000` | `0x1A10_0FFF` | `apb_fll_if` → `soc_clk_rst_gen` |
| GPIO | `0x1A10_1000` | `0x1A10_1FFF` | `apb_gpio` |
| uDMA | `0x1A10_2000` | `0x1A10_3FFF` | `udma_subsystem` |
| SoC ctrl | `0x1A10_4000` | `0x1A10_4FFF` | `apb_soc_ctrl` |
| ADV timer | `0x1A10_5000` | `0x1A10_5FFF` | `apb_adv_timer` |
| SoC event gen | `0x1A10_6000` | `0x1A10_6FFF` | `soc_event_generator` |
| FC EU | `0x1A10_9000` | `0x1A10_AFFF` | `apb_interrupt_cntrl` (trong `fc_subsystem`) |
| Timer | `0x1A10_B000` | `0x1A10_BFFF` | `apb_timer_unit` |
| FC HWPE | `0x1A10_C000` | `0x1A10_CFFF` | `fc_hwpe` |
| Stdout | `0x1A10_F000` | `0x1A10_FFFF` | Simulation stdout |
| Debug | `0x1A11_0000` | `0x1A11_FFFF` | `dm_top` (qua `apb2per`) |
| Dummy | `0x1A12_0000` | `0x1A12_0008` | `apb_dummy_registers` |

## 5. uDMA subsystem

### 5.1 Kiến trúc
- `udma_core`: APB interface, RX/TX channel register, arbiter, 2 master L2 (`tcdm_udma_rx`, `tcdm_udma_tx`), clock gating cho từng peripheral (`REG_CG`).
- Mỗi peripheral nhận 2 clock: `sys_clk` (= `soc_clk`, phía channel) và `per_clk` (phía I/O). Dữ liệu đi qua `udma_dc_fifo` (dual-clock FIFO).
- APB decode: `PADDR[11:7]` chọn slot (128 byte mỗi slot), `PADDR[6:2]` chọn register.

### 5.2 Peripheral ID và địa chỉ (cấu hình mặc định của PULP)

| Slot | PER_ID | Peripheral | Base address | Event ID (`4·PER_ID + k`) |
|---|---|---|---|---|
| 0 | — | uDMA ctrl (`REG_CG` 0x00, `REG_CFG_EVT` 0x04, `REG_RST` 0x08) | `0x1A10_2000` | — |
| 1 | 0 | UART0 | `0x1A10_2080` | 0–3 |
| 2 | 1 | QSPI0 | `0x1A10_2100` | 4–7 |
| 3 | 2 | I2C0 | `0x1A10_2180` | 8–11 |
| 4 | 3 | I2C1 | `0x1A10_2200` | 12–15 |
| 5 | 4 | SDIO | `0x1A10_2280` | 16–19 |
| 6 | 5 | I2S | `0x1A10_2300` | 20–23 |
| 7 | 6 | Camera | `0x1A10_2380` | 24–27 |
| 8 | 7 | Filter | `0x1A10_2400` | 28–31 |
| 9 | 8 | HyperBus | `0x1A10_2480` | 32–35 |
| 10–17 | 9–16 | HyperBus channel 0–7 | `0x1A10_2500`… | 36–67 |

`k`: 0 = RX done, 1 = TX done, 2–3 = event riêng của peripheral (ví dụ CMD của SPI, error).
**Lưu ý:** Bảng trên suy ra từ công thức `PER_ID_*` trong `udma_subsystem.sv:183–191`. Driver trong PULP-SDK phải dùng cùng thứ tự này.

### 5.3 Register chung của một peripheral (ví dụ UART, `udma_uart_reg_if.sv`)
| Offset | Register | Mô tả |
|---|---|---|
| 0x00 | `RX_SADDR` | Địa chỉ L2 bắt đầu của buffer RX |
| 0x04 | `RX_SIZE` | Số byte |
| 0x08 | `RX_CFG` | `continuous`, `datasize`, `en`, `clr`; đọc `pending` |
| 0x0C | `RX_INTCFG` | |
| 0x10–0x1C | `TX_SADDR`, `TX_SIZE`, `TX_CFG`, `TX_INTCFG` | Tương tự cho TX |
| 0x20 | `STATUS` | busy |
| 0x24 | `UART_SETUP` | parity, bit length, stop bit, clkdiv |
| 0x28 | `ERROR` | Overflow, parity error |
| 0x2C | `IRQ_EN` | |
| 0x30 / 0x34 | `VALID` / `DATA` | Đọc RX không qua DMA |

### 5.4 Software sequence (TX một buffer qua UART)
1. Ghi `REG_CG` (`0x1A10_2000`): set bit `PER_ID_UART` để bật clock cho UART.
2. Ghi `UART_SETUP`: cấu hình baud (clkdiv), 8N1.
3. Ghi `TX_SADDR` = địa chỉ buffer trong L2, `TX_SIZE` = số byte.
4. Ghi `TX_CFG.en = 1`.
5. Chờ event `4·0 + 1 = 1` (qua FC EU / `soc_event_generator`), hoặc poll `TX_CFG.pending`.

## 6. `apb_soc_ctrl` register map (`0x1A10_4000`)

| Offset | Name | Access | Reset | Mô tả |
|---|---|---|---|---|
| 0x00 | `INFO` | RO | `{NB_CORES, NB_CLUSTERS}` | `[31:16]` số core, `[15:0]` số cluster |
| 0x04 | `FCBOOT` | RW | `0x1A00_0080` | Boot address của FC |
| 0x08 | `FCFETCH` | RW | 0 | FC fetch enable (top-level gán `fc_fetch_en_i=1`) |
| 0x10–0x1C | `PADFUN0..3` | RW | 0 | 2 bit/pad × 64 pad (không có tác dụng, HDS_01 L1) |
| 0x20–0x5C | `PADCFG0..15` | RW | 0 | 8 bit/pad (dùng `[4:0]`) × 4 pad/register |
| 0x70 | `CLUSTER_CTRL` | RW | `byp=1, pow=0, fetch=0, rstn=1` | `[0]` byp, `[1]` pow, `[2]` fetch_en (**không được nối** vào cluster), `[3]` rstn |
| 0x74 | `JTAGREG` | RW | 0 | `[7:0]` ghi ra TAP; `[15:8]` đọc từ TAP (sync) |
| 0x78 | `CTRL_PER` | RW | 0 | `[0]` `sel_hyper_axi` (khi có `HYPER_RAM`) |
| 0x7C | `CLUSTER_IRQ` | RW | 0 | `[0]` IRQ gửi sang cluster |
| 0x80 / 0x84 | `CLUSTER_BOOT_ADDR0/1` | RW | 0 | Boot address cluster (64-bit); **không được nối** vào cluster (HDS_08 L1) |
| 0xA0 | `CORESTATUS` | RW | 0 | `[31]` EOC, `[30:0]` status; testbench dùng để kết thúc test |
| 0xC0 | `CS_RO` | RO | | Mirror của `CORESTATUS` |
| 0xC4 | `BOOTSEL` | RO | pad | `{30'b0, bootsel[1:0]}` |
| 0xC8 | `CLKSEL` | RO | | `sel_fll_clk` |

## 7. Các peripheral APB khác

### 7.1 GPIO (`apb_gpio`, `0x1A10_1000`)
| Offset | Register |
|---|---|
| 0x00 | `PADDIR_00_31` (1 = output) |
| 0x04 | `GPIOEN_00_31` (bật clock gating input) |
| 0x08 | `PADIN_00_31` (RO) |
| 0x0C / 0x10 / 0x14 | `PADOUT` / `PADOUTSET` / `PADOUTCLR` |
| 0x18 | `INTEN` |
| 0x1C / 0x20 | `INTTYPE` (2 bit/pad: fall, rise, both…) |
| 0x24 | `INTSTATUS` (clear-on-read) |
| 0x28–0x34 | `PADCFG` (4 bit/pad) → `pad_cfg_o[41+i]` |
| 0x38… | Bank 32–63 (chỉ dùng khi `NGPIO > 32`) |

### 7.2 Timer (`apb_timer_unit`, `0x1A10_B000`)
`CFG_LO/HI` (0x00/0x04: enable, reset, irq_en, cascade 64-bit, prescaler, ref_clk select), `VAL_LO/HI` (0x08/0x0C), `CMP_LO/HI` (0x10/0x14), `START_LO/HI`, `RESET_LO/HI`. Interrupt khi `VAL == CMP`.

### 7.3 SoC event generator (`0x1A10_6000`)
- `EVENT` (0x00): ghi bit để sinh SW event.
- `FC_MASK_0..7` (0x04–0x20), `CL_MASK_0..7` (0x24–0x40), `PR_MASK_0..7` (0x44–0x60): mask 256 event cho từng đích FC / cluster / peripheral (uDMA trigger).
- Bên trong có `soc_event_queue` + `soc_event_arbiter`: nhiều event cùng cycle được serialize thành ID 8-bit, đẩy sang FC EU FIFO (`REG_FIFO`) và cluster (async FIFO).

### 7.4 FC interrupt controller (`apb_interrupt_cntrl`, `0x1A10_9000`)
`MASK` / `MASK_SET` / `MASK_CLEAR` (0x00–0x08), `INT` / `INT_SET` / `INT_CLEAR` (0x0C–0x14), `ACK` (0x18–0x20), `FIFO` (0x24: ID event SoC đang chờ). 32 line IRQ tới core FC; IRQ "SoC event" báo FIFO không rỗng.

### 7.5 FLL interface (`0x1A10_0000`)
`apb_fll_if` → `apb2per` → 3 FLL. Mỗi FLL có các register `STATUS`, `CFG1`, `CFG2`, `INTEG`. Offset cụ thể theo `apb_fll_if`: **[TBD]**.

## 8. Clock / Reset / CDC
| Path | Cơ chế |
|---|---|
| uDMA channel (`soc_clk`) ↔ I/O (`per_clk`) | `udma_dc_fifo` / `io_tx_fifo_dc` trong IP từng peripheral |
| Camera `cam_clk_i`, I2S `sck`, SDIO | Clock ngoài; CDC trong IP |
| `ref_clk` → timer | `pulp_sync_wedge` (edge detect) |
| GPIO input | 2-FF sync trong `apb_gpio` |

## 9. Verification
| ID | Mục tiêu | Phương pháp |
|---|---|---|
| V1 | Decode 11 APB slave, vùng trống | Directed |
| V2 | uDMA RX/TX mỗi peripheral với VIP (UART, SPI flash, I2C EEPROM, HyperRAM, camera, I2S) | Regression `tests/` |
| V3 | Event ID đúng bảng §5.2 | Directed + SVA |
| V4 | Đọc/ghi reset value của `apb_soc_ctrl` | Register test tự sinh |
| V5 | GPIO interrupt theo `INTTYPE` | Directed |
| V6 | Timer compare / cascade 64-bit | Directed |
| V7 | `CORESTATUS[31]` kết thúc simulation | Testbench |

## 10. Open issues
| ID | Nội dung |
|---|---|
| O2 | Offset register của `apb_fll_if` |
| O3 | Có đồng bộ bảng PER_ID với PULP-SDK hiện tại không |
