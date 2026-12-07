# HDS-05 — Debug Subsystem

| Mục | Giá trị |
|---|---|
| Tài liệu | HDS_05_debug |
| Phiên bản | 0.1 (draft) |
| Module | `dmi_jtag`, `dm_top` (riscv-dbg 0.4.1), `jtag_tap_top` (repo `pulp`), `lint_jtag_wrap` (adv_dbg_if), `tcdm_arbiter_2x1`, `apb2per` |
| Source | `pulp_soc/rtl/pulp_soc/pulp_soc.sv:240–980`, `rtl/pulp/jtag_tap_top.sv` |
| Tài liệu cha | [HAS_pulp.md](HAS_pulp.md) |

## 1. Overview

### 1.1 Mô tả
Hệ thống có 2 đường debug dùng chung một cổng JTAG. Hai TAP (Test Access Port) nối nối tiếp (daisy-chain):

```
pad TDI → dmi_jtag (TAP #1, RISC-V DTM) → int_td → jtag_tap_top (TAP #2, PULP TAP) → pad TDO
```

1. **RISC-V debug (chuẩn):** `dmi_jtag` (DTM: Debug Transport Module) → DMI → `dm_top` (Debug Module). Dùng với OpenOCD/GDB để halt/step/breakpoint cho FC và 8 core cluster. DM có SBA (System Bus Access) để đọc/ghi bộ nhớ.
2. **PULP TAP (legacy):** `jtag_tap_top` (`tap_top` của `jtag_pulp`), gồm:
   - Memory chain → `lint_jtag_wrap` (adv_dbg_if): truy cập bộ nhớ qua JTAG, nhanh để nạp chương trình;
   - Config register 9-bit: `[7:0]` trao đổi với `apb_soc_ctrl.JTAGREG`, `[8]` = `sel_fll_clk` (bypass FLL).

### 1.2 Features
| # | Feature |
|---|---|
| F1 | RISC-V External Debug Spec 0.13, IDCODE `0x249511C3` (`DMI_JTAG_IDCODE`) |
| F2 | `NrHarts = 1024` (hart ID 10-bit), hart selectable: FC `0x3E0` và cluster `0x000–0x007` |
| F3 | DM là slave bộ nhớ (program buffer, abstract command) tại `0x1A11_0000`, truy cập qua APB → `apb2per` |
| F4 | SBA master 32-bit + PULP JTAG master → `tcdm_arbiter_2x1` → port `tcdm_debug` của SoC interconnect |
| F5 | Halt request: `dm_debug_req[0x3E0]` → FC; `dm_debug_req[i]` → `cluster_dbg_irq_valid_o[i]` |
| F6 | Bypass FLL qua JTAG khi boot (`sel_fll_clk`) |

### 1.3 Limitations
- `ndmreset_o` và `dmactive_o` của `dm_top` không nối, nên **non-debug-module reset không có tác dụng**.
- `dmi_rst_no`, `tdo_oe_o` không nối.
- `testmode_i = 0` (cứng).
- `ReadByteEnable = 0`.

## 2. Parameters
| Parameter | Giá trị | Nguồn |
|---|---|---|
| `IdcodeValue` | `0x249511C3` | `pulp_soc_defines.sv` |
| `NrHarts` | 1024 | `pulp_soc.sv:240` |
| `BusWidth` | 32 | |
| `SelectableHarts` | bit `0x3E0` và `0x000..0x007` | `SEL_HARTS_FX()` |
| `FC_CORE_CLUSTER_ID` / `CL_CORE_CLUSTER_ID` | 31 / 0 | |
| `JTAGREGSIZE` (PULP TAP confreg) | 9 | `jtag_tap_top.sv` |

**Hart ID:** `{cluster_id[5:0], 1'b0, core_id[3:0]}`. FC = `{31, 0, 0}` = `0x3E0`; cluster core i = `0x000 + i`.

## 3. Block diagram

![Sơ đồ khối hệ thống debug (JTAG, Debug Module)](diagrams/hds05_debug.svg)

*Nguồn: [diagrams/hds05_debug.drawio](diagrams/hds05_debug.drawio)*

## 4. Functions

### 4.1 JTAG chain
| Vị trí | TAP | IR | Ghi chú |
|---|---|---|---|
| 1 (gần TDI) | `dmi_jtag` | 5 bit (IDCODE, DTMCS, DMI) | Chuẩn RISC-V |
| 2 (gần TDO) | `jtag_tap_top` / `tap_top` | 4 bit **[TBD — xác nhận trong `jtag_pulp`]** | Chọn memory / confreg / … |

OpenOCD phải khai báo 2 TAP (xem `rtl/tb/pulpissimo_debug.cfg`).

### 4.2 Debug Module (`dm_top`)
- Clock `soc_clk`, reset `soc_rstn`.
- DMI request/response CDC từ `tck` sang `soc_clk` (bên trong `dmi_jtag`).
- Slave port (`dm_slave_*`): core truy cập debug ROM / program buffer khi vào debug mode (`dm::HaltAddress`, `dm::ExceptionAddress` tương đối với `0x1A11_0000`).
- Master port (SBA): `s_lint_riscv_jtag_bus`, với `wen = ~we` để chuyển sang quy ước TCDM.

### 4.3 PULP TAP (`jtag_tap_top`)
- Confreg 9 bit (`jtagreg`, `SYNC=0`, `tck` domain):
  - Capture: `{1'b0, soc_jtag_reg_sync[7:0]}`, với `soc_jtag_reg_sync` là `soc_jtag_reg_i` qua 2-FF trên `tck`;
  - Update: `soc_jtag_reg_o = confreg[7:0]` → `apb_soc_ctrl` (sync trên `soc_clk`); `sel_fll_clk_o = confreg[8]`.
- Memory chain: `axireg_sel_o`, `dbg_axi_scan_in/out` → `lint_jtag_wrap` → `s_lint_pulp_jtag_bus`.

### 4.4 Arbitration
`tcdm_arbiter_2x1` (`soc_clk`): `tcdm_bus_0 = PULP JTAG`, `tcdm_bus_1 = RISC-V SBA` → `tcdm_debug`. Chính sách: **fixed priority**, `bus_0` (PULP JTAG) thắng `bus_1` (SBA) khi cùng request (`tcdm_arbiter_2x1.sv:46–55`). Nếu PULP TAP truy cập liên tục, SBA có thể bị starve.

## 5. Interfaces
| Signal | Dir | Domain | Mô tả |
|---|---|---|---|
| `jtag_tck_i`, `jtag_tms_i`, `jtag_tdi_i`, `jtag_trst_ni` | in | tck | |
| `jtag_tdo_o` | out | tck | Output của TAP #2 |
| `dm_debug_req[NrHarts-1:0]` | internal | soc_clk | |
| `cluster_dbg_irq_valid_o[NB_CORES-1:0]` | out | soc_clk → cluster | Level; cluster core tự đồng bộ **[TBD]** |
| `tcdm_debug` | master | soc_clk | Vào SoC interconnect |
| APB `0x1A11_0000` | slave | soc_clk | DM memory |

## 6. Clock / Reset / CDC
| Crossing | Cơ chế |
|---|---|
| tck → soc_clk (DMI) | `dmi_cdc` trong `dmi_jtag` |
| tck → soc_clk (PULP memory chain) | Trong `lint_jtag_wrap` / adv_dbg_if |
| soc_clk → tck (`soc_jtag_reg`) | 2-FF trong `jtag_tap_top` |
| tck → soc_clk (`soc_jtag_reg_o`) | `r_jtag_regi_sync` trong `apb_soc_ctrl` |
| tck → clock mux (`sel_fll_clk`) | **Không có synchronizer**, dùng trực tiếp làm select của clock mux. Cần kiểm tra glitch-free (CDC waiver) |
| soc_clk → cluster_clk (`dbg_irq_valid`) | **[TBD]** |

## 7. Software / tool flow
1. OpenOCD cấu hình chain 2 TAP; target `riscv` với hart `0x3E0` (FC).
2. Nạp chương trình: SBA (chuẩn) hoặc PULP TAP memory chain (nhanh hơn).
3. Halt cluster core: chọn hart `0..7` qua `dmcontrol.hartsel`.

## 8. Verification
| ID | Mục tiêu | Phương pháp |
|---|---|---|
| V1 | Đọc IDCODE của cả 2 TAP | `jtag_pkg` testbench |
| V2 | Halt / resume / single-step FC và cluster core | `SimJTAG` + OpenOCD (remote bitbang) |
| V3 | SBA read/write L2, TCDM | Directed |
| V4 | Arbiter khi PULP TAP và SBA truy cập cùng lúc | Directed |
| V5 | `sel_fll_clk` qua confreg | Directed |
| V6 | Compliance debug test | `pulpissimo_compliance_test.cfg` |

## 9. Open issues
| ID | Nội dung |
|---|---|
| O1 | `ndmreset` không nối: có cần reset hệ thống từ debugger không? |
| O2 | `sel_fll_clk` cross domain không sync |
| O3 | Xác nhận đồng bộ `dbg_irq_valid` ở cluster |
