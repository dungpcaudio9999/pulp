# HDS-01 — PULP Top-level, Pad Frame và Safe Domain

| Mục | Giá trị |
|---|---|
| Tài liệu | HDS_01_top_safe_domain |
| Phiên bản | 0.1 (draft) |
| Module | `pulp`, `pad_frame`, `safe_domain`, `pad_control`, `jtag_tap_top` |
| Source | `rtl/pulp/*.sv`, `rtl/includes/*` (repo `pulp` @ `b6ae547`) |
| Tài liệu cha | [HAS_pulp.md](HAS_pulp.md) |

## 1. Overview

### 1.1 Mô tả
`pulp` là top-level của chip. Module này chỉ nối dây giữa 4 khối con:
- `pad_frame`: instance các pad I/O;
- `safe_domain`: domain always-on (pad routing, reset synchronizer, slow clock, DFT tie-off);
- `soc_domain`: xem HDS_02;
- `cluster_domain`: xem HDS_04.

### 1.2 Features
- Pad I/O dùng model `pad_functional_pd` / `pad_functional_pu`; tổng cộng 73 vị trí cấu hình pad mỗi pad có cấu hình 6-bit (`pad_cfg[72:0][5:0]`).
- Mapping cố định giữa peripheral và pad: QSPI, UART, Camera, SDIO, 2×I2C, I2S, 32 GPIO, HyperBus (2×8 DQ).
- Đồng bộ reset POR (Power-On Reset) theo `ref_clk`.
- `slow_clk`: ASIC dùng thẳng `ref_clk`; FPGA dùng `fpga_slow_clk_gen`.

### 1.3 Limitations và known issues
| ID | Mô tả | Source |
|---|---|---|
| L1 | `pad_control` **không thực hiện pad multiplexing**. Port `pad_mux_i` bị comment trong `pad_control.sv:27` và trong `safe_domain.sv:284`. Các thanh ghi `PADFUN0..3` của `apb_soc_ctrl` vì thế không có tác dụng lên pad. | `pad_control.sv` |
| L2 | Chỉ bit `[0]` của `pad_cfg` được dùng (nối vào `PEN`: pull enable). Các bit `[5:1]` (drive strength…) không nối. HyperBus pad luôn có `PEN=1`. | `pad_frame.sv` |
| L3 | `safe_domain_reg_if.sv`, `rtc_clock.sv`, `rtc_date.sv` có trong repo nhưng **không được instance**. Đây là dead code từ PULPissimo (sleep, RTC, retention). | `grep` toàn repo |
| L4 | DFT tie-off: `test_mode_o`, `test_clk_o`, `dft_cg_enable_o`, `mode_select_o` = 0. | `safe_domain.sv` |
| L5 | Camera pad và I2S SDI chỉ là input (`out_* = 0`). | `pad_control.sv` |

## 2. Parameters

| Module | Parameter | Mặc định | Mô tả |
|---|---|---|---|
| `pulp` | `CORE_TYPE_FC` | 0 | Loại core FC (0 = CV32E40P, 1 = Ibex IMC, 2 = Ibex EC) |
| `pulp` | `CORE_TYPE_CL` | 0 | Loại core cluster |
| `pulp` | `USE_FPU` | 1 | FPU cho FC |
| `pulp` | `USE_HWPE` | 1 | HWPE tại FC |
| `pulp` | `USE_HWPE_CL` | 1 | HWPE trong cluster |
| `safe_domain` | `N_UART`, `N_SPI`, `N_I2C` | 1, 1, 2 | Số instance peripheral được route ra pad |
| `safe_domain` | `FLL_DATA_WIDTH`, `FLL_ADDR_WIDTH` | 32, 32 | Không dùng |

Localparam của `pulp` (`pulp.sv:82–115`): `AXI_ADDR_WIDTH=32`, `AXI_CLUSTER_SOC_DATA_WIDTH=64`, `AXI_SOC_CLUSTER_DATA_WIDTH=32`, `AXI_USER_WIDTH=6`, `AXI_SOC_CLUSTER_ID_WIDTH = pkg_soc_interconnect::AXI_ID_OUT_WIDTH (=5)`, `AXI_CLUSTER_SOC_ID_WIDTH = 5 + clog2(NB_SLAVE=4) = 7`, `EVENT_WIDTH=8`, `LOG_DEPTH=3`, `BUFFER_WIDTH=8`.

## 3. Block diagram

![Sơ đồ khối top-level và safe_domain](diagrams/hds01_top_safe_domain.svg)

*Nguồn: [diagrams/hds01_top_safe_domain.drawio](diagrams/hds01_top_safe_domain.drawio)*

### 3.1 Quan hệ giữa các khối
| From | To | Tín hiệu | Ghi chú |
|---|---|---|---|
| `pad_frame` | `safe_domain` | `in_*_o` | Giá trị đọc từ pad |
| `safe_domain` | `pad_frame` | `out_*_o`, `oe_*_o`, `pad_cfg_o[72:0][5:0]` | Dữ liệu ra, output enable, cấu hình pad |
| `soc_domain` | `safe_domain` | Peripheral output, `pad_cfg_o[383:0]`, `gpio_*` | |
| `safe_domain` | `soc_domain` | Peripheral input, `rst_no`, `slow_clk_o` | |
| `pad_frame` | `soc_domain` | `ref_clk`, `jtag_*`, `bootsel` | Đi trực tiếp, không qua `safe_domain` mux |
| `soc_domain` | `cluster_domain` | AXI async S2C/C2S, events, `cluster_clk`, `cluster_rstn` | Xem HDS_02 §7 |

## 4. Functions

### 4.1 Pad frame (`pad_frame.sv`)
Mỗi pad là một `pad_functional_pd` (pull-down) hoặc `pad_functional_pu` (pull-up), với các chân:
- `OEN = ~oe` (output enable active-low);
- `I` = dữ liệu ra; `O` = dữ liệu vào;
- `PEN = ~pad_cfg[n][0]` (pull enable active-low).

Model `pad_functional_*` là behavioral; khi làm ASIC cần thay bằng cell pad của foundry.

### 4.2 Pad control (`pad_control.sv`)
Gồm 3 phần, đều là logic tổ hợp:
1. **OE:** `oe_<pad>_o` lấy từ OE của peripheral. Ví dụ `oe_spim_sdio0 = ~spi_oen_i[0][0]`, `oe_i2c1_scl = i2c_scl_oe_i[1]`. Một số pad có OE cố định: SPI CSN/SCK, SDIO CLK, UART TX, HyperBus CK/CKN/CS/RESET = 1 (luôn output); UART RX và Camera = 0 (luôn input).
2. **Data out:** `out_<pad>_o` = output của peripheral (bảng §5.2).
3. **Data in:** output tới peripheral = `in_<pad>_i`.

Pad config: `pad_cfg_o[40:0] = pad_cfg_i[40:0]`. Với `i = 0..31`, `pad_cfg_o[41+i] = {2'b00, gpio_cfg_i[i][3:0]}`. Nghĩa là cấu hình pad GPIO lấy từ `apb_gpio`, không lấy từ `apb_soc_ctrl`.

### 4.3 Reset (`safe_domain.sv:495`)
```
pad_reset_n → rst_ni → s_rstn → rstgen(clk=ref_clk_i) → s_rstn_sync
rst_no = s_rstn  (chưa đồng bộ; soc_domain tự đồng bộ lại trong soc_clk_rst_gen)
```
Trên FPGA: `s_rstn_sync = s_rstn` (không có synchronizer).

### 4.4 JTAG TAP (`jtag_tap_top.sv`)
`pulp.sv` không instance trực tiếp module này. Tuy vậy, file được liệt kê trong `Bender.yml` và được **`pulp_soc` instance** (`jtag_tap_top_i`, `pulp_soc.sv:933`) làm TAP thứ 2 trong chuỗi JTAG, nằm sau `dmi_jtag`. JTAG pad nối thẳng tới `soc_domain` (`jtag_tck_i` …). Chi tiết xem [HDS_05](HDS_05_debug.md).

## 5. Interfaces

### 5.1 Chip-level pins (`pulp.sv`)

| Nhóm | Pin | Dir | Peripheral | Ghi chú |
|---|---|---|---|---|
| QSPI | `pad_spim_sdio[3:0]`, `pad_spim_csn[1:0]`, `pad_spim_sck` | inout | uDMA QSPI #0 | |
| UART | `pad_uart_rx`, `pad_uart_tx` | inout | uDMA UART #0 | |
| Camera | `pad_cam_pclk`, `pad_cam_hsync`, `pad_cam_vsync`, `pad_cam_data[7:0]` | in | uDMA CAM | Input only |
| SDIO | `pad_sdio_clk`, `pad_sdio_cmd`, `pad_sdio_data[3:0]` | inout | uDMA SDIO | |
| I2C0/1 | `pad_i2c{0,1}_sda`, `pad_i2c{0,1}_scl` | inout | uDMA I2C #0/#1 | Open-drain qua OE |
| I2S | `pad_i2s0_sck`, `pad_i2s0_ws`, `pad_i2s0_sdi`, `pad_i2s1_sdi` | inout/in | uDMA I2S (slave) | |
| GPIO | `pad_gpios[31:0]` | inout | `apb_gpio` | |
| HyperBus | `pad_hyper_dq0[7:0]`, `pad_hyper_dq1[7:0]`, `ck`, `ckn`, `csn0/1`, `rwds0/1`, `reset` | inout | uDMA HyperBus | |
| System | `pad_reset_n`, `pad_xtal_in`, `pad_bootsel0/1` | in | | |
| JTAG | `pad_jtag_tck/tdi/tdo/tms/trst` | inout | Debug | |

### 5.2 Mapping peripheral → pad (data out)
| Pad | Nguồn |
|---|---|
| `spim_sdio[k]` | `spi_sdo_i[0][k]` |
| `spim_csn[k]`, `spim_sck` | `spi_csn_i[0][k]`, `spi_clk_i[0]` |
| `uart_tx` | `uart_tx_i` |
| `sdio_*` | `sdio_clk_i`, `sdio_cmd_i`, `sdio_data_i[k]` |
| `i2c{n}_sda/scl` | `i2c_sda_out_i[n]`, `i2c_scl_out_i[n]` |
| `i2s0_sck/ws` | `i2s_slave_sck_i`, `i2s_slave_ws_i` |
| `gpios[31:0]` | `gpio_out_i[31:0]` |
| `hyper_dq0/dq1` | `hyper_dq_i[7:0]`, `hyper_dq_i[15:8]` |

## 6. Registers
Khối này không có thanh ghi. Pad config được ghi từ `apb_soc_ctrl` (`PADCFG0..15`, HDS_03) và `apb_gpio`.

## 7. Integration guideline
- Khi port sang ASIC: thay `pad_functional_*` bằng pad cell của foundry; nối `pad_cfg[5:1]` vào drive strength / Schmitt trigger nếu cell có hỗ trợ.
- Khi cần pin-mux thật: bỏ comment `pad_mux_i` và hiện thực mux 4:1 cho mỗi pad (2 bit/pad, đã có trong `REG_PADFUN*`).
- FPGA: dùng `rtl/pulpemu/pulpemu.sv` (`pad_functional_xilinx`, `fpga_clk_gen`, `fpga_bootrom`).

## 8. Clock, reset, CDC
| Signal | Domain | Ghi chú |
|---|---|---|
| `ref_clk_i` | ref | Từ `pad_xtal_in` |
| `rstn_por` | ref (sync trên ASIC) | Đi sang `soc_domain.rstn_glob_i` |
| Peripheral I/O | `per_clk` hoặc clock ngoài (cam_pclk, sdio, i2s sck) | `pad_control` là logic tổ hợp, nên không có CDC trong khối |

## 9. Verification
| ID | Mục tiêu | Phương pháp |
|---|---|---|
| V1 | Kiểm tra connectivity của toàn bộ 73 pad với peripheral | Formal connectivity check / directed test qua VIP |
| V2 | Pull enable theo `PADCFG` bit0 | Test ghi `PADCFGx`, quan sát `PEN` |
| V3 | GPIO cfg đi đúng `pad_cfg_o[41+i]` | Directed |
| V4 | Reset release đồng bộ với `ref_clk` | Assertion: `s_rstn_sync` deassert ở cạnh lên `ref_clk` |
| V5 | Lint: các port không dùng (`pad_mux_i`, `pad_cfg[5:1]`) | Waiver có lý do |

## 10. Open issues
- Có cần bổ sung pin-mux không (L1)?
- Có xóa dead code (L3) hay tích hợp lại sleep/RTC không?
