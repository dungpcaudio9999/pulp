# HDS-06 — Cluster DMA (MCHAN)

| Mục | Giá trị |
|---|---|
| Tài liệu | HDS_06_mchan |
| Phiên bản | 0.1 (draft) |
| Module | `dmac_wrap` (pulp_cluster) → `mchan` (IP `mchan` v1.2.3) |
| Source | `pulp_cluster/rtl/dmac_wrap.sv`, `mchan/rtl/{top,ctrl_unit,trans_unit,tcdm_unit,ext_unit,misc,include}` |
| Tài liệu cha | [HDS_04_cluster.md](HDS_04_cluster.md) |

## 1. Overview

### 1.1 Mô tả
MCHAN (Multi-CHANnel DMA) chuyển dữ liệu giữa TCDM (L1 của cluster) và bộ nhớ ngoài cluster (L2, peripheral) qua AXI. Mỗi core có control port riêng, nên có thể đẩy lệnh DMA mà không phải tranh chấp với core khác. Ngoài ra FC và cluster còn có một port chung mỗi bên. Khi transfer kết thúc, MCHAN gửi event/IRQ về core đã ra lệnh, nên core có thể ngủ (`p.elw`) trong lúc chờ.

### 1.2 Features
| # | Feature | Giá trị trong PULP |
|---|---|---|
| F1 | Control port | `NB_CTRLS = 10`: 8 port core (demux), 1 port cluster, 1 port FC |
| F2 | Transfer ID đồng thời | `NB_TRANSFERS = 2·NB_CORES = 16` |
| F3 | Queue | Per-ctrl queue depth 2 (`CTRL_TRANS_QUEUE_DEPTH`), global queue `2·NB_CORES = 16`, 2D queue depth 4 |
| F4 | Hướng | TX: TCDM → ext (`opc=0`); RX: ext → TCDM (`opc=1`) |
| F5 | Kích thước 1 lệnh | 1 … 2^17 − 1 byte (`MCHAN_LEN_WIDTH = 17`, lưu `len−1`) |
| F6 | 2D transfer | Có, cho phía ext và/hoặc phía TCDM (count, stride 31 bit) |
| F7 | Ext side | AXI4 master 64-bit, `NB_OUTSND_BURSTS = 8`, `MCHAN_BURST_LENGTH = 256` byte |
| F8 | TCDM side | 4 port 32-bit vào HCI (`NB_DMAS = 4`), `TCDM_ADD_WIDTH = 16` |
| F9 | Kết thúc | Event (`ele`), IRQ (`ile`), broadcast (`ble`) tùy theo bit trong lệnh |

### 1.3 Limitations
| ID | Mô tả |
|---|---|
| L1 | Địa chỉ TCDM chỉ lấy 16 bit thấp (`TCDM_ADD_WIDTH = 16`), đủ cho 64 KiB. Phần cao của địa chỉ không được kiểm tra. |
| L2 | Ghi sai thứ tự (ví dụ ghi STATUS giữa chừng một lệnh) đưa FSM về `IDLE` và **bỏ lệnh dở dang mà không báo lỗi** (nhánh `// ERROR` trong `ctrl_fsm.sv`). |
| L3 | `term_event_cl_o` / `term_irq_cl_o` được đưa vào `cluster_peripherals`, nhưng ở phiên bản này không thấy được dùng thêm. |
| L5 | **AXI error response bị bỏ qua:** `RRESP`/`BRESP` chỉ được buffer (`ext_r_buffer`, `ext_b_buffer`), không được `ext_rx_if`/`ext_tx_if` dùng. Transfer bị `SLVERR/DECERR` vẫn báo hoàn tất bình thường. |
| L4 | Phía SoC, `dma_pe_irq_valid_i` bị gán `'0` tại `pulp.sv`, nên IRQ DMA của FC không tới được SoC; chỉ còn event (`dma_pe_evt`). |

## 2. Parameters

| Parameter | Mặc định trong IP | Giá trị trong PULP | Nguồn |
|---|---|---|---|
| `NB_CTRLS` | 4 | 10 | `pulp_cluster.sv:704` |
| `NB_TRANSFERS` | 8 | 16 | `dmac_wrap.sv` |
| `CTRL_TRANS_QUEUE_DEPTH` | 2 | 2 | |
| `GLOBAL_TRANS_QUEUE_DEPTH` | 2 | 16 | |
| `TWD_QUEUE_DEPTH` | 4 | 4 | |
| `TCDM_ADD_WIDTH` | 16 | 16 | `pulp_cluster` |
| `EXT_ADD_WIDTH` | 32 | 32 | |
| `NB_OUTSND_TRANS` | 8 | 8 | |
| `MCHAN_BURST_LENGTH` | 64 | 256 | |
| `AXI_DATA_WIDTH` / `AXI_ID_WIDTH` / `AXI_USER_WIDTH` | 64 / 4 / 6 | 64 / 5 / 6 | |
| `PE_ID_WIDTH` | 1 | 9 (`NB_CORES+1`) | |

## 3. Block diagram

![Sơ đồ khối MCHAN (dmac_wrap)](diagrams/hds06_mchan.svg)

*Nguồn: [diagrams/hds06_mchan.drawio](diagrams/hds06_mchan.drawio)*

| Sub-block | Chức năng |
|---|---|
| `ctrl_unit` (`ctrl_if`, `ctrl_fsm`) | Một FSM cho mỗi control port: nhận chuỗi word cấu hình, cấp transfer ID, đẩy lệnh vào queue |
| `trans_allocator` | Quản lý 16 transfer ID: cấp phát, trạng thái busy, giải phóng |
| `trans_queue`, `twd_trans_queue`, `twd_trans_splitter` | Queue riêng mỗi port; lệnh 2D được tách thành nhiều lệnh 1D |
| `trans_arbiter_wrap` | Round-robin giữa các port → global queue |
| `trans_unit` (`trans_aligner`, `trans_buffers`) | Căn chỉnh dữ liệu giữa phía TCDM (32-bit) và phía AXI (64-bit), địa chỉ không aligned |
| `tcdm_unit` | 4 port TCDM: `tcdm_tx_if` đọc TCDM, `tcdm_rx_if` ghi TCDM |
| `ext_unit` | AXI master: tách burst, sinh ID (`ext_tid_gen`), buffer AW/W/B/AR/R |
| `synch_unit` | Theo dõi transfer xong, sinh `term_event` / `term_irq` cho port đã ra lệnh |

## 4. Interfaces (`dmac_wrap`)

| Group | Signal | Dir | Ghi chú |
|---|---|---|---|
| Clock/Reset | `clk_i`, `rst_ni`, `test_mode_i` | in | `cluster_clk` |
| Core ctrl | `ctrl_slave[NB_CORES]` (XBAR_TCDM_BUS) | slave | Từ `core_demux` → `periph_demux` (vùng `0x1020_7800`) |
| Cluster ctrl | `cl_ctrl_slave` (XBAR_PERIPH_BUS) | slave | Periph xbar ID 6 (`0x1020_1800`) |
| FC ctrl | `fc_ctrl_slave` (XBAR_PERIPH_BUS) | slave | Periph xbar ID 7 (`0x1020_1C00`) |
| TCDM | `tcdm_master[4]` (hci_core) | master | Vào HCI |
| AXI | `ext_master` (AXI_BUS 64-bit) | master | Vào `cluster_bus_wrap` |
| Event | `term_event_o[NB_CORES]`, `term_irq_o[NB_CORES]` | out | Tới EU: `dma_events[i][0]` = event, `[1]` = irq (bit 8/9 của event line) |
| Event | `term_event_cl_o`, `term_irq_cl_o` | out | Port cluster |
| Event | `term_event_pe_o`, `term_irq_pe_o` | out | Port FC → `edge_propagator_tx` → SoC (`dma_pe_evt`, `dma_pe_irq`) |
| Status | `busy_o` | out | Dùng cho cluster busy / clock gating |

## 5. Register và programming model

### 5.1 Address map
Mỗi control port thấy cùng một bộ register (offset `addr[3:0]`):

| Port | Base address |
|---|---|
| Core i (private, nhanh nhất) | `0x1020_7800` (mỗi core truy cập port của chính nó) |
| Cluster (chung) | `0x1020_1800` |
| FC | `0x1020_1C00` (qua AXI S2C) |

| Offset | Name | Read | Write |
|---|---|---|---|
| `0x00` | `CMD` | Cấp phát và trả về transfer ID (`[3:0]`); có thể bị stall khi hết ID | Chuỗi word cấu hình lệnh (§5.2) |
| `0x04` | `STATUS` | `[15:0]` = busy theo từng ID, `[31:16]` = allocated theo từng ID | Ghi mask để giải phóng các ID (`trans_alloc_clr`) |

### 5.2 Command word (word đầu tiên ghi vào `CMD`)

| Bit | Field | Mô tả |
|---|---|---|
| `[16:0]` | `LEN` | Số byte (phần cứng lưu `LEN − 1`) |
| `[17]` | `OPC` | 0 = TX (TCDM → ext), 1 = RX (ext → TCDM) |
| `[18]` | `INC` | 1 = tăng địa chỉ (incremental) |
| `[19]` | `TWD_EXT` | 2D phía ext |
| `[20]` | `ELE` | Bật event line khi xong |
| `[21]` | `ILE` | Bật interrupt line khi xong |
| `[22]` | `BLE` | Broadcast event tới mọi core |
| `[23]` | `TWD_TCDM` | 2D phía TCDM |

### 5.3 Chuỗi ghi vào `CMD` (theo `ctrl_fsm.sv`)
1. *(Khuyến nghị)* **Đọc** `CMD` → nhận transfer ID.
2. Ghi command word.
3. Ghi địa chỉ TCDM.
4. Ghi địa chỉ ext (32-bit).
5. Nếu `TWD_EXT = 1`: ghi ext `COUNT` (byte mỗi dòng), rồi ext `STRIDE`.
6. Nếu `TWD_TCDM = 1`: ghi TCDM `COUNT`, rồi TCDM `STRIDE`.

Các word phải được ghi liên tiếp từ cùng một port. FSM nằm trong các state `CMD → TCDM → EXT → TWD_*`. Truy cập khác giữa chừng sẽ hủy lệnh (L2).

### 5.4 Software sequence: copy 1D từ L2 vào TCDM, chờ bằng event
```c
id = *(volatile uint32_t*)(0x10207800 + 0x00);                // 1. lấy ID
*(volatile uint32_t*)(0x10207800) = size | (1<<17) | (1<<18) | (1<<20); // RX, INC, ELE
*(volatile uint32_t*)(0x10207800) = tcdm_addr;
*(volatile uint32_t*)(0x10207800) = l2_addr;
while ((*(volatile uint32_t*)(0x10207804)) & (1u << id))    // 2. chờ busy = 0
    eu_evt_maskWaitAndClr(1 << 8);                           //    ngủ trên event DMA (bit 8)
*(volatile uint32_t*)(0x10207804) = 1u << id;               // 3. giải phóng ID
```
`eu_evt_maskWaitAndClr` là hàm tượng trưng cho thao tác đọc `EVENT_WAIT_CLEAR` của Event Unit (HDS_07).

## 6. Hoạt động chi tiết
- **Arbitration:** Round-robin giữa 10 port (`mchan_arbiter`, `mchan_rr_flag_req`). Lệnh được đẩy vào global queue và thực thi theo thứ tự FIFO.
- **Tách burst:** `trans_unpack` tách lệnh theo ranh giới aligned `MCHAN_BURST_LENGTH = 256` byte của địa chỉ ext (`trans_unpack.sv:105–191`). Burst đầu dài `256 − (ext_addr mod 256)` byte, các burst sau dài 256 byte. Vì 256 chia hết 4096, burst không bao giờ vượt ranh giới 4 KiB của AXI. Tối đa 8 burst đang chờ.
- **2D:** `twd_trans_splitter` sinh `LEN / COUNT` lệnh 1D, mỗi lệnh dài `COUNT` byte, địa chỉ tăng thêm `STRIDE`.
- **Kết thúc:** Khi mọi beat của một transfer ID xong (phía TCDM với RX, phía AXI B-channel với TX), `synch_unit` xóa busy bit và phát pulse event/IRQ tới port ra lệnh (nếu `ELE`/`ILE`), hoặc tới mọi core (nếu `BLE`).

## 7. Clock / Reset / CDC
Toàn bộ MCHAN chạy trên `cluster_clk`, reset `rst_ni` của cluster. Không có CDC bên trong. CDC sang SoC nằm ở `axi_cdc_src` của cluster và `edge_propagator_tx` (event FC).

## 8. Verification
| ID | Mục tiêu | Phương pháp |
|---|---|---|
| V1 | RX/TX 1D, kích thước 1 … 2^17−1 byte, địa chỉ không aligned ở cả 2 phía | Random + scoreboard so sánh L2/TCDM |
| V2 | 2D ext, 2D TCDM, 2D cả 2 phía | Directed |
| V3 | 10 port ra lệnh đồng thời, hết 16 ID → stall đọc `CMD` | Stress |
| V4 | Event/IRQ tới đúng core; `BLE` broadcast | SVA trên `term_event_o` |
| V5 | Chuỗi ghi sai thứ tự → lệnh bị hủy, không treo | Negative test |
| V6 | AXI backpressure, response lỗi (`SLVERR`) | AXI VIP |
| V7 | Burst cắt đúng ranh giới 256 byte, không vượt 4 KiB | SVA trên AW/AR |

## 9. Open issues
| ID | Nội dung |
|---|---|
| O1 | Có cần bổ sung báo lỗi AXI (L5) không |
| O3 | Có dùng `term_*_cl` không, hay bỏ |
