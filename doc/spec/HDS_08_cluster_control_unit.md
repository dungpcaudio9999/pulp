# HDS-08 — Cluster Control Unit (`cluster_control_unit`)

| Mục | Giá trị |
|---|---|
| Tài liệu | HDS_08_cluster_control_unit |
| Phiên bản | 0.1 (draft) |
| Module | `cluster_control_unit` (IP `cluster_peripherals` v2.1.0), instance `cluster_control_unit_i` trong `pulp_cluster/rtl/cluster_peripherals.sv` |
| Source | `cluster_peripherals/cluster_control_unit/cluster_control_unit.sv` (399 dòng) |
| Tài liệu cha | [HDS_04_cluster.md](HDS_04_cluster.md) |

## 1. Overview

### 1.1 Mô tả
Cluster Control Unit (CCU) là slave 0 của periph xbar trong cluster (`0x1020_0000`). Nó chứa các register điều khiển cấp cluster:
- fetch enable và boot address của từng core;
- cờ EOC (End Of Computation);
- clock gating toàn cluster;
- cấu hình HCI/TCDM arbitration, bật HWPE, tắt FP register file;
- logic halt dây chuyền khi debug.

### 1.2 Features
| # | Feature |
|---|---|
| F1 | 8 boot address 32-bit (reset = `BOOT_ADDR = 0x1C00_0000`) |
| F2 | Fetch enable riêng từng core (reset = 0) |
| F3 | Boot FSM: tùy chọn tự boot core 0 từ ROM (`en_sa_boot_i`), tự fetch toàn bộ core (`fetch_en_i`) |
| F4 | `eoc_o` (End of Computation) |
| F5 | `cluster_cg_en_o` |
| F6 | HCI control: `arb_policy[1:0]`, `hwpe_prio`, `low_prio_max_stall[7:0]`; `hwpe_en_o`; `fregfile_disable_o`; `TCDM_arb_policy_o[1:0]` |
| F7 | Debug: halt mask, resume, status; halt dây chuyền khi một core trong mask bị halt |
| F8 | Protocol: `gnt = 1` luôn, `r_valid` trễ 1 cycle, `r_opc = 0` (không báo lỗi) |

### 1.3 Limitations và phát hiện
| ID | Mô tả | Source |
|---|---|---|
| L1 | **Cluster không tự boot từ SoC.** `cluster_domain.sv:287–289` gán `en_sa_boot_i = 0` và `fetch_en_i = 0`. Tín hiệu `cluster_fetch_enable_o` / `cluster_boot_addr_o` của SoC (`apb_soc_ctrl.CLUSTER_CTRL[2]`, `CLUSTER_BOOT_ADDR0/1`) **không được nối** vào cluster. FC phải ghi trực tiếp `BOOT_ADDR[i]` và `FETCH_EN` của CCU qua AXI. | `cluster_domain.sv`, `pulp.sv:1150` |
| L2 | **Debug halt không hoạt động:** `core_halt_o` / `core_resume_o` không được nối, và `core_halted_i` (`dbg_core_halted`) không có driver vì port debug của core bị comment (`pulp_cluster.sv:901–903`). `DBG_STATUS` trả giá trị không xác định (X trong simulation). | `pulp_cluster.sv` |
| L3 | `event_o` (register `EVENT`) không được nối. | `cluster_peripherals.sv` |
| L4 | **Decode đọc/ghi không đối xứng ở vùng `addr[7:6] = 1x`:** ghi dùng `addr[5:3]` (`0x80` → policy[0], `0x88` → policy[1]); đọc dùng `addr[3]` (mọi offset có `addr[3] = 0` trả policy[0], `= 1` trả policy[1]). | `cluster_control_unit.sv` |
| L5 | Đọc `BOOT_ADDR` trả `boot_addr_n` (giá trị combinational next-state). Đọc `0x40 + 4·i` với `i ≥ 8` vượt chỉ số mảng: kết quả không xác định. | |
| L6 | Không có error response cho offset không tồn tại (trả 0). | |

## 2. Parameters
| Parameter | Mặc định | Giá trị PULP |
|---|---|---|
| `NB_CORES` | 4 | 8 |
| `PER_ID_WIDTH` | 5 | `NB_CORES + NB_MPERIPHS` = 9 |
| `ROM_BOOT_ADDR` | `0x1A00_0000` | `0x1A00_0000` |
| `BOOT_ADDR` | `0x1C00_0000` | `0x1C00_0000` |

## 3. Block diagram

![Sơ đồ khối cluster_control_unit](diagrams/hds08_cluster_control_unit.svg)

*Nguồn: [diagrams/hds08_cluster_control_unit.drawio](diagrams/hds08_cluster_control_unit.drawio)*

## 4. Interfaces

| Signal | Dir | Nối tới (PULP) | Ghi chú |
|---|---|---|---|
| `clk_i`, `rst_ni` | in | `cluster_clk`, reset cluster | |
| `en_sa_boot_i` | in | `1'b0` | Stand-alone boot từ ROM |
| `fetch_en_i` | in | `1'b0` | Fetch toàn bộ core (qua 2-FF sync) |
| `speriph_slave` | slave | Periph xbar ID 0 | XBAR_PERIPH_BUS |
| `fetch_enable_o[8]` | out | `core_region.fetch_en_i` | |
| `boot_addr_o[8][32]` | out | `core_region.boot_addr_i` | Ibex: `& 0xFFFF_FF00` |
| `eoc_o` | out | `pulp_cluster.eoc_o` | |
| `cluster_cg_en_o` | out | `cluster_clock_gate` | |
| `hci_ctrl_o` | out | `cluster_interconnect_wrap` | |
| `hwpe_en_o` | out | `hwpe_subsystem` | |
| `fregfile_disable_o` | out | `core_region` | Tắt FP register file |
| `TCDM_arb_policy_o[1:0]` | out | `cluster_interconnect_wrap` | |
| `core_halted_i`, `core_halt_o`, `core_resume_o` | | Không nối (L2) | |
| `event_o` | out | Không nối (L3) | |

## 5. Register map (base `0x1020_0000`)

| Offset | Name | R/W | Reset | Bit | Mô tả |
|---|---|---|---|---|---|
| `0x00` | `EOC` | RW | 0 | `[0]` | End of computation |
| `0x08` | `FETCH_EN` | RW | 0 | `[7:0]` | Fetch enable core 0..7 |
| `0x10` | `EVENT` | W | 0 | `[0]` | Không nối (đọc trả 0) |
| `0x18` | `HCI_CTRL` | RW | 0 | `[7:0]` `low_prio_max_stall`; `[8]` `hwpe_prio`; `[10:9]` `arb_policy`; `[11]` `HWPE_EN`; `[12]` `FREGFILE_DIS` | |
| `0x20` | `CLUSTER_CG_EN` | RW | 0 | `[0]` | Cho phép clock gating cluster |
| `0x28` | `DBG_RESUME` / `DBG_STATUS` | W / R | — | `[7:0]` | W: pulse resume; R: `core_halted_i` (L2) |
| `0x38` | `DBG_HALT_MASK` | RW | 0 | `[7:0]` | Core tham gia halt dây chuyền |
| `0x40 + 4·i` | `BOOT_ADDR[i]` | RW | `0x1C00_0000` | `[31:0]` | i = 0…7 |
| `0x80` | `TCDM_ARB_POLICY0` | RW | 0 | `[0]` | `TCDM_arb_policy_o[0]` (xem L4) |
| `0x88` | `TCDM_ARB_POLICY1` | RW | 0 | `[0]` | `TCDM_arb_policy_o[1]` |

Decode: `addr[7:6]` chọn nhóm (00 = control, 01 = boot addr, 1x = arb policy), `addr[5:3]` chọn register trong nhóm 00 (bước 8 byte), `addr[5:2]` chọn boot addr.

## 6. Hoạt động chi tiết

### 6.1 Boot FSM
| State | Hành động | Next |
|---|---|---|
| `RESET` | — | `BOOT` |
| `BOOT` | Nếu `en_sa_boot_i`: `boot_addr[0] = ROM_BOOT_ADDR`, `fetch_en[0] = 1` | `WAIT_FETCH` |
| `WAIT_FETCH` | Chờ `fetch_en_i` (sau 2-FF sync): `fetch_en = '1` | `LIMBO` |
| `LIMBO` | Giữ nguyên | `LIMBO` |

Trong PULP cả hai input đều bằng 0, nên FSM dừng ở `WAIT_FETCH`. Mọi việc khởi động do software làm qua register.

### 6.2 Debug halt dây chuyền (thiết kế gốc)
`core_halted_any = |(core_halted_i & DBG_HALT_MASK) & ~core_resume_o`. Ở cạnh lên của tín hiệu này, `core_halt_o = DBG_HALT_MASK`: khi một core trong nhóm bị halt, mọi core khác trong nhóm cũng bị halt. Logic này hiện không có tác dụng (L2).

### 6.3 Bus protocol
- `gnt = 1` mọi lúc, nên không bao giờ stall.
- `r_valid` và `r_rdata` được register, trễ 1 cycle sau `req`. Cả lệnh ghi cũng nhận `r_valid`.
- Đọc chỉ được decode khi `req && wen` (`wen = 1` là đọc). Ghi khi `req && !wen`.

## 7. Software sequence: FC khởi động cluster (theo RTL hiện tại)
1. Cấu hình FLL cluster; ghi `apb_soc_ctrl.CLUSTER_CTRL` (`0x1A10_4070`) với `pow = 1`, `byp = 0`, `rstn = 1` để cluster ra khỏi reset.
2. Với mỗi core i: ghi `BOOT_ADDR[i]` (`0x1020_0040 + 4·i`) = entry point trong L2.
3. *(Tùy chọn)* Ghi `HCI_CTRL`, `CLUSTER_CG_EN`.
4. Ghi `FETCH_EN` (`0x1020_0008`) = `0xFF`.
5. Chờ kết thúc: poll `EOC` (`0x1020_0000`) hoặc chờ event cluster (DMA FC event / SoC event).

## 8. Verification
| ID | Mục tiêu | Phương pháp |
|---|---|---|
| V1 | Reset value, read-back mọi register | Register test |
| V2 | `BOOT_ADDR[i]` + `FETCH_EN` → core i fetch đúng địa chỉ | Directed |
| V3 | Đọc/ghi `0x80`, `0x88`, `0x90`, `0x98` để lộ L4 | Directed |
| V4 | `HCI_CTRL` ảnh hưởng arbitration HCI | Performance test |
| V5 | `r_valid` đúng 1 cycle sau `req`, `r_id` echo | SVA |
| V6 | `CLUSTER_CG_EN` + cluster idle → clock bị gate | Directed |
| V7 | Lint: `core_halted_i` không có driver (L2) | Lint waiver hoặc sửa RTL |

## 9. Open issues
| ID | Nội dung |
|---|---|
| O1 | L1: nối `cluster_fetch_enable` / `cluster_boot_addr` từ SoC, hay giữ cách boot bằng software? Cần cập nhật tài liệu firmware tương ứng |
| O2 | L2: kích hoạt lại các port debug halt/resume của core |
| O3 | L4: sửa decode đọc cho đối xứng với decode ghi |
