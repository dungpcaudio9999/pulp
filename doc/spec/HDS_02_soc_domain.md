# HDS-02 — SoC Domain (`soc_domain` / `pulp_soc`)

| Mục | Giá trị |
|---|---|
| Tài liệu | HDS_02_soc_domain |
| Phiên bản | 0.1 (draft) |
| Module | `soc_domain` → `pulp_soc` |
| Source | `rtl/pulp/soc_domain.sv`; `pulp_soc` v3.0.1: `rtl/pulp_soc/*`, `rtl/fc/*`, `rtl/components/*` |
| Tài liệu cha | [HAS_pulp.md](HAS_pulp.md) |
| Liên quan | [HDS_03](HDS_03_soc_peripherals.md) (peripheral), [HDS_05](HDS_05_debug.md) (debug) |

## 1. Overview

### 1.1 Mô tả
`soc_domain` là wrapper mỏng (`soc_domain.sv`, 237 dòng), chỉ chuyển parameter và port xuống `pulp_soc`. `pulp_soc` chứa:
- Fabric Controller (FC);
- L2 memory và Boot ROM;
- SoC interconnect;
- SoC peripheral (HDS_03);
- sinh clock/reset cho toàn chip;
- debug (HDS_05);
- cầu AXI bất đồng bộ sang cluster.

### 1.2 Features
| # | Feature |
|---|---|
| F1 | FC: CV32E40P (`riscv_core`), `PULP_SECURE=1` (M+U mode, PMP), `FPU=1`, `Zfinx=1`, `PULP_CLUSTER=0`; hoặc Ibex nếu `CORE_TYPE≠0` |
| F2 | `hart id` của FC: `{cluster_id=31, 1'b0, core_id=0}` = `0x3E0` |
| F3 | L2: 4 bank interleaved × 32768 word × 32-bit = 512 KiB; 2 bank private × 32 KiB; latency 1 cycle (`tc_sram`) |
| F4 | Boot ROM: `ROM_ADDR_WIDTH=13` (8192 word = 32 KiB) |
| F5 | SoC interconnect: TCDM crossbar (interleaved + contiguous) + AXI crossbar + AXI-Lite→APB |
| F6 | AXI slave 64-bit từ cluster (async), AXI master 32-bit sang cluster (async) |
| F7 | 3 FLL (`gf22_FLL` model) + bypass mux, 2 `rstgen` |
| F8 | FC HWPE (`fc_hwpe`, 4 port TCDM), tùy chọn `USE_HWPE` |

### 1.3 Limitations
- `gf22_FLL` là model behavioral của FLL GF22. Khi chuyển node công nghệ phải thay FLL.
- FLL bị bỏ khi `PULP_FPGA_EMUL` (dùng `fpga_clk_gen`).
- `AXI_DATA_IN_WIDTH` phải là 64 và `AXI_OUT_DATA_WIDTH` phải là 32 (localparam cố định trong `soc_interconnect_wrap`).

## 2. Parameters (`pulp_soc`)

| Parameter | Mặc định trong `pulp_soc` | Giá trị từ `pulp` | Mô tả |
|---|---|---|---|
| `CORE_TYPE` | 0 | `CORE_TYPE_FC`=0 | |
| `USE_FPU` | 1 | 1 | |
| `USE_HWPE` | 1 | 1 | |
| `USE_ZFINX` | 1 | (default) | F-extension dùng chung integer RF |
| `AXI_DATA_IN_WIDTH` | 64 | 64 | C2S |
| `AXI_DATA_OUT_WIDTH` | 32 | 32 | S2C |
| `AXI_ID_IN_WIDTH` | 6 | 7 | |
| `AXI_ID_OUT_WIDTH` (localparam) | 5 | 5 | `1 + clog2(9)` |
| `AXI_USER_WIDTH` | 6 | 6 | |
| `CDC_FIFOS_LOG_DEPTH` | 3 | — | Độ sâu FIFO = 8 |
| `EVNT_WIDTH` | 8 | 8 | |
| `NB_CORES` | 8 | 8 | Dùng cho debug hart mask |
| `NB_HWPE_PORTS` | 4 | — | |
| `NGPIO` / `NPAD` / `NBIT_PADCFG` / `NBIT_PADMUX` | 43 / 64 / 6 / 2 | — | `NPAD`, `NBIT_PADCFG` không được thay đổi |
| `N_UART` / `N_SPI` / `N_I2C` | 1 / 1 / 2 | 1 / 1 / 2 | |

Localparam nội bộ: `NB_L2_BANKS = NB_L2_CHANNELS = 4`, `L2_BANK_SIZE = 32768` word, `NB_L2_BANKS_PRI = 2`, `NrHarts = 1024`.

## 3. Block diagram

![Sơ đồ khối pulp_soc](diagrams/hds02_soc_domain.svg)

*Nguồn: [diagrams/hds02_soc_domain.drawio](diagrams/hds02_soc_domain.drawio)*

## 4. Sub-blocks

### 4.1 `fc_subsystem` (`rtl/fc/fc_subsystem.sv`)
- Core: `riscv_core` (CV32E40P) khi `CORE_TYPE=0`. Khi `CORE_TYPE=1/2` dùng `ibex_core` với `boot_addr & 0xFFFF_FF00`, vì Ibex tự cộng offset `0x80`.
- Instruction/data port của core → 2 port TCDM (`tcdm_fc_instr`, `tcdm_fc_data`) vào SoC interconnect.
- `apb_interrupt_cntrl` (FC event unit) là APB slave tại `0x1A10_9000` (HDS_03). Nó sinh `irq_i/irq_id_i` cho core, nhận event từ `soc_event_generator`.
- `fc_hwpe` (khi `USE_HWPE=1`): config qua APB `0x1A10_C000`, 4 master port TCDM vào L2.
- Debug: `debug_req_i` từ `dm_top`.

### 4.2 `soc_interconnect_wrap` (`rtl/pulp_soc/soc_interconnect_wrap.sv`)

**Masters:**

| # | Master | Bus |
|---|---|---|
| 0 | FC data (có remap `0x000xxxxx → 0x1C0xxxxx`) | TCDM |
| 1 | FC instr | TCDM |
| 2 | uDMA TX | TCDM |
| 3 | uDMA RX | TCDM |
| 4 | Debug (`lint_jtag_wrap` / DM SBA) | TCDM |
| 5–8 | Cluster AXI 64-bit → `axi64_2_lint32_wrap` → 4 TCDM | TCDM |
| + | FC HWPE `tcdm_hwpe[NR_HWPE_PORTS]` | TCDM |

**Slaves và address rules:**

| Rule set | idx | Vùng | Đích |
|---|---|---|---|
| `L2_DEMUX_RULES` | 1 | `0x1C00_0000–0x1C01_0000`, `0x1A00_0000–0x1A04_0000` | contiguous crossbar |
| | 2 | `0x1C01_0000–0x1C09_0000` | interleaved crossbar |
| | 0 (default) | Các vùng khác | AXI path |
| `CONTIGUOUS_CROSSBAR_RULES` | 0 / 1 / 2 | private bank 0 / private bank 1 / Boot ROM | `l2_private_slaves[0..1]`, `boot_rom_slave` |
| `AXI_CROSSBAR_RULES` | 0 | `0x1000_0000–0x1040_0000` | `axi_slave_plug` → cluster |
| | 1 | `0x1A10_0000–0x1A40_0000` | AXI→AXI-Lite→APB (`apb_peripheral_bus`) |

Địa chỉ không khớp → `tcdm_error_slave` (trả `r_opc` = error).

**Interleaving L2:** offset = `addr − 0x1C01_0000`; bank = `offset[3:2]` (4 bank, word interleave); word trong bank = `offset[18:4]` (`INTL_MEM_ADDR_WIDTH = 15`, `l2_ram_multi_bank.sv:61`).

### 4.3 `l2_ram_multi_bank` và `boot_rom`
- Mỗi bank là một `tc_sram` (tech_cells_generic), 1 cycle latency, handshake TCDM (`req/gnt/r_valid`).
- `boot_rom`: ROM 8K × 32. Simulation nạp nội dung từ file; FPGA dùng `fpga_bootrom`.

### 4.4 CDC tới cluster (`pulp_soc.sv:448–760`)
| Instance | Hướng | Mô tả |
|---|---|---|
| `axi_cdc_dst` | Cluster → SoC | Nhận 5 channel AW/W/B/AR/R qua `async_data_slave_*` (wptr/rptr/data, gray code) |
| `axi_cdc_src` | SoC → Cluster | `async_data_master_*` |
| `cdc_fifo_gray_src` | SoC → Cluster | Event 8-bit (`async_cluster_events_*`) |
| `edge_propagator_rx` ×3 | Cluster → SoC | `dma_pe_evt`, `dma_pe_irq`, `pf_evt` (2 tín hiệu sau bị gán `'0` ở top) |

### 4.5 `soc_clk_rst_gen` (`rtl/pulp_soc/soc_clk_rst_gen.sv`)
- 3 × `gf22_FLL`: `i_fll_soc`, `i_fll_per`, `i_fll_cluster`. Cấu hình qua `apb_fll_if` (APB `0x1A10_0000`) → `apb2per`.
- 3 × `pulp_clock_mux2`: `sel_fll_clk_i = 1` chọn `ref_clk_i` (bypass).
- `rstgen` SoC (`soc_clk`) và Cluster (`cluster_clk`): synchronizer 2-FF + test mode bypass.
- Simulation: `freq_meter` đo tần số các FLL.

### 4.6 Cluster control
`apb_soc_ctrl` (HDS_03 §6) sinh `cluster_pow_o`, `cluster_byp_o`, `cluster_fetch_enable_o`, `cluster_boot_addr_o`, `cluster_irq_o`. `cluster_rtc_o = ref_clk_i`. `cluster_rstn_o = s_cluster_rstn && s_cluster_rstn_soc_ctrl` (`pulp_soc.sv:412`), tức AND của output `rstgen` cluster và bit `CLUSTER_CTRL[3]`. Tín hiệu này cũng là reset phía SoC của `axi_cdc_src` và event FIFO.

## 5. Interfaces

### 5.1 Interface inventory (`pulp_soc` / `soc_domain`)

| Group | Signals | Dir | Clock | Protocol |
|---|---|---|---|---|
| Clock/Reset | `ref_clk_i`, `slow_clk_i`, `test_clk_i`, `rstn_glob_i` | in | — | |
| DFT | `mode_select_i`, `dft_cg_enable_i`, `dft_test_mode_i` | in | — | |
| Boot | `bootsel_i[1:0]`, `fc_fetch_en_valid_i`, `fc_fetch_en_i` | in | | Level |
| JTAG | `jtag_tck_i`, `jtag_trst_ni`, `jtag_tms_i`, `jtag_tdi_i`, `jtag_tdo_o` | in/out | `tck` | IEEE 1149.1 |
| Pad | `pad_cfg_o`, `pad_mux_o`, `gpio_in_i`, `gpio_out_o`, `gpio_dir_o`, `gpio_cfg_o` | | `soc_clk` | Level |
| Peripheral I/O | `uart_*`, `cam_*`, `i2c_*`, `i2s_*`, `spi_*`, `sdio_*`, `hyper_*`, `timer_ch*_o` | | `per_clk` / ext | Xem HDS_03 |
| Cluster ctrl | `cluster_clk_o`, `cluster_rstn_o`, `cluster_rtc_o`, `cluster_fetch_enable_o`, `cluster_boot_addr_o[63:0]`, `cluster_test_en_o`, `cluster_pow_o`, `cluster_byp_o`, `cluster_irq_o`, `cluster_busy_i`, `dbg_irq_valid_o[NB_CORES-1:0]` | | | Level |
| Cluster events | `async_cluster_events_{wptr,rptr,data}` | | async | Gray FIFO |
| Cluster DMA events | `dma_pe_evt_{valid_i,ack_o}`, `dma_pe_irq_{valid_i,ack_o}`, `pf_evt_{valid_i,ack_o}` | | async | 4-phase edge |
| C2S AXI | `async_data_slave_{aw,w,b,ar,r}_{wptr,rptr,data}` | | async | AXI CDC |
| S2C AXI | `async_data_master_{aw,w,b,ar,r}_{wptr,rptr,data}` | | async | AXI CDC |

### 5.2 Độ rộng AXI CDC (default)
| Channel | C2S width (bit) | S2C width (bit) |
|---|---|---|
| AW | 80 | 78 |
| W | 79 | 43 |
| B | 15 | 13 |
| AR | 74 | 72 |
| R | 80 | 46 |

Async data bus = `2^LOG_DEPTH × width` (8 entry).

## 6. Registers
Khối không có thanh ghi riêng. Cấu hình nằm trong `apb_soc_ctrl`, `apb_fll_if` và FC EU (HDS_03).

## 7. Clock / Reset / CDC

| Clock | Khối sử dụng |
|---|---|
| `soc_clk` | FC, interconnect, L2, ROM, APB, `apb_soc_ctrl`, DM |
| `per_clk` | uDMA peripheral (`udma_subsystem` nhận cả `soc_clk` và `per_clk`) |
| `cluster_clk` | Chỉ sinh ra rồi xuất sang cluster |
| `ref_clk` | `apb_timer_unit` / `apb_adv_timer` (qua `pulp_sync_wedge`), FLL ref |
| `jtag_tck` | `dmi_jtag`, PULP TAP, `lint_jtag_wrap` |

Reset: `rstn_glob_i` → `rstgen` (`soc_clk`) → `s_soc_rstn`. Cluster: `rstgen` (`cluster_clk`).

**Danh sách CDC cần sign-off:** AXI C2S/S2C, event FIFO, edge propagator, `ref_clk` sync wedge, JTAG ↔ SoC (DMI, `soc_jtag_reg`, `sel_fll_clk`), FLL clock mux (glitch-free?).

## 8. Integration guideline
- Mọi master mới gắn vào SoC interconnect phải là TCDM 32-bit. Nếu là master AXI, dùng thêm `axi_slave_plug`.
- Khi thêm vùng địa chỉ: cập nhật `soc_mem_map.svh`, các rule trong `soc_interconnect_wrap`, `periph_bus_defines.sv` và `pulp.h` của SDK.
- `pkg_soc_interconnect::NR_SOC_TCDM_MASTER_PORTS` ảnh hưởng `AXI_ID_OUT_WIDTH`, và do đó ảnh hưởng độ rộng CDC ở cả `pulp.sv`.

## 9. Verification
| ID | Requirement | Phương pháp |
|---|---|---|
| V1 | Mỗi master truy cập đúng slave theo bảng §4.2 | Directed test + SVA decoder |
| V2 | Truy cập vùng trống → error response | Directed |
| V3 | FC alias `0x0000_xxxx` → `0x1C00_xxxx` (chỉ data port) | Directed |
| V4 | L2 interleave đúng bank | Formal / scoreboard |
| V5 | AXI C2S/S2C: không mất/nhân đôi transaction khi các clock khác nhau | Random clock ratio, AXI VIP |
| V6 | FLL bypass (`sel_fll_clk`) | Directed qua JTAG TAP |
| V7 | Throughput cluster → L2: 4 port 32-bit song song | Performance test |

## 10. Open issues
| ID | Nội dung |
|---|---|
| O2 | `pulp_clock_mux2` có glitch-free không (tech cell) |
| O3 | Quy trình nạp nội dung Boot ROM (file `.cde`/`.hex`) |
