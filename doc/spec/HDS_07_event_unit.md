# HDS-07 — Cluster Event Unit (`event_unit_flex`)

| Mục | Giá trị |
|---|---|
| Tài liệu | HDS_07_event_unit |
| Phiên bản | 0.1 (draft) |
| Module | `event_unit_top` (IP `event_unit_flex` 1.4.1), instance `event_unit_flex_i` trong `cluster_peripherals` |
| Source | `event_unit_flex/rtl/*.sv`, `pulp_cluster/rtl/cluster_peripherals.sv`, `cluster_event_map.sv`, `periph_demux.sv` |
| Tài liệu cha | [HDS_04_cluster.md](HDS_04_cluster.md) |

## 1. Overview

### 1.1 Mô tả
Event Unit (EU) điều khiển việc đồng bộ và ngủ của 8 core trong cluster. Nó gom mọi nguồn event (DMA, timer, HWPE, SoC, SW event, barrier, mutex, dispatch) thành một event line 32-bit cho mỗi core, rồi làm 2 việc:
- **Interrupt:** event không bị mask trong `IRQ_MASK` → `irq_req`/`irq_id` tới core;
- **Sleep/wake-up:** core đọc một register "wait" → EU tắt clock core (`core_clock_en_o = 0`) cho tới khi có event không bị mask trong `EVT_MASK`. Lúc đó EU bật lại clock và trả kết quả đọc.

Nhờ cơ chế này, barrier/mutex/chờ DMA không tốn năng lượng busy-wait và có latency wake-up thấp.

### 1.2 Features
| # | Feature | Giá trị |
|---|---|---|
| F1 | Core | `NB_CORES = 8`, event buffer 32 bit/core |
| F2 | SW event | `NB_SW_EVT = 8`, gửi tới tập core tùy chọn (mask) |
| F3 | HW barrier | `NB_BARR = 8` (`= NB_CORES`) |
| F4 | HW mutex | `NB_HW_MUT = 1`, kèm message 32-bit |
| F5 | HW dispatch | FIFO `DISP_FIFO_DEPTH = 8` value, phát cho "team" core |
| F6 | SoC event FIFO | `SOC_FIFO_DEPTH = 8`, ID 8-bit (`EVNT_WIDTH`) |
| F7 | 2 đường truy cập | Periph xbar (`0x1020_0800`, mọi master); direct link riêng từng core (`0x1020_7C00`, có sleep) |
| F8 | IRQ | 32 line/core, ID 5-bit; **line số lớn hơn ưu tiên hơn** (`fl1_loop`: find-last-one) |
| F9 | Debug | `dbg_req_i` → `core_dbg_req_o`; một debug request cũng đánh thức core đang ngủ |

### 1.3 Limitations
| ID | Mô tả |
|---|---|
| L1 | Vùng inter-cluster FIFO (`addr[10:7] = 1111`) chỉ là dummy: `gnt = 0`, nên **truy cập sẽ treo bus**. |
| L2 | `message_master` không dùng (`req = 0`). |
| L3 | Barrier arbitration phía demux dùng `ff1` (core số nhỏ thắng); không round-robin. |
| L4 | Chỉ truy cập qua direct link (`0x1020_7C00`) mới có sleep. Đọc register "wait" qua periph xbar không làm core ngủ. |

## 2. Parameters
| Parameter | Mặc định IP | Giá trị PULP |
|---|---|---|
| `NB_CORES` | 8 | 8 |
| `NB_SW_EVT` | 8 | 8 |
| `NB_BARR` | 8 | `NB_CORES` = 8 |
| `NB_HW_MUT` | 1 | 1 |
| `MUTEX_MSG_W` | 32 | 32 |
| `DISP_FIFO_DEPTH` | 8 | 8 |
| `PER_ID_WIDTH` | 9 | `NB_CORES + 1` = 9 |
| `EVNT_WIDTH` | 8 | 8 |
| `SOC_FIFO_DEPTH` | 8 | 8 |

## 3. Block diagram

![Sơ đồ khối event_unit_top](diagrams/hds07_event_unit.svg)

*Nguồn: [diagrams/hds07_event_unit.drawio](diagrams/hds07_event_unit.drawio)*

| Sub-block | Chức năng |
|---|---|
| `periph_FIFO_id` | Pipeline stage cho periph port (relax timing) |
| `event_unit_interface_mux` | Decode địa chỉ cho cả 2 đường; arbiter barrier giữa các core |
| `event_unit_core` ×8 | Register của từng core, event buffer, FSM clock gating, sinh IRQ |
| `hw_barrier_unit` ×8 | Trigger mask, status, target mask |
| `hw_mutex_unit` ×1 | FSM `UNLOCKED/LOCKED`, hàng đợi core chờ (ff1) |
| `hw_dispatch` | FIFO value + team config, mỗi core có read pointer riêng |
| `interc_sw_evt_trig` | Phát SW event từ periph port (dùng bởi FC, DMA…) |
| `soc_periph_fifo` | FIFO ID event từ SoC |

## 4. Event line (mỗi core, `cluster_event_map.sv`)

| Bit | Nguồn |
|---|---|
| `[7:0]` | SW event 0–7 |
| `[8]` | DMA `term_event` của core này |
| `[9]` | DMA `term_irq` của core này |
| `[11:10]` | Cluster timer lo / hi |
| `[15:12]` | Accelerator (HWPE) event |
| `[16]` | Barrier |
| `[17]` | Mutex |
| `[18]` | Dispatch |
| `[23:22]` | Cluster event từ SoC |
| `[27]` | SoC periph FIFO không rỗng |
| Còn lại | 0 |

## 5. Register map

### 5.1 Đường periph xbar (base `0x1020_0800`, decode `addr[10:7]`)

Vùng EU qua xbar rộng 2 KiB (`0x1020_0800–0x1020_0FFF`), chiếm 2 slot ID 2–3. `xbar_pe_wrap` gộp cả 2 slot vào một port duy nhất (`SPER_EVENT_U_ID`); port `speriph_slave[3]` trong `cluster_peripherals` chỉ là dummy, không bao giờ nhận request.

| Vùng | Offset | Đích |
|---|---|---|
| Core unit i | `0x000 + 0x40·i` (i = 0…7) | Register của core i (§5.3), không có wait/sleep |
| Barrier j | `0x400 + 0x20·j` (j = 0…7) | §5.5 |
| SW event trigger | `0x600 + 4·n` (n = 0…7) | Ghi mask core (0 = mọi core) để phát SW event n |
| SoC event FIFO | `0x700` | Đọc: `[31]` valid, `[7:0]` ID; đọc khi FIFO không rỗng sẽ pop |
| Inter-cluster | `0x780` | Dummy, treo bus (L1) |

### 5.2 Đường direct link (base `0x1020_7C00`, mỗi core thấy register của chính mình, decode `addr[9:6]`)

| Offset | Nhóm | Ghi chú |
|---|---|---|
| `0x000–0x03F` | Core register (§5.3) | Có `EVENT_WAIT` / `EVENT_WAIT_CLEAR` (sleep) |
| `0x080–0x08C` | HW dispatch (§5.6) | |
| `0x0C0` | HW mutex 0 (§5.7) | |
| `0x100 + 4·n` | Ghi: phát SW event n tới mask core trong `wdata` (0 = mọi core) | |
| `0x140 + 4·n` | Đọc: phát SW event n, rồi **ngủ** chờ event | "trigger and wait" |
| `0x180 + 4·n` | Đọc: phát SW event n, ngủ, rồi xóa buffer | "trigger, wait and clear" |
| `0x200 + 0x20·j` | Barrier j (§5.5) | Có trigger-and-wait |

### 5.3 Core register (offset trong nhóm core)

| Offset | Name | R/W | Mô tả |
|---|---|---|---|
| `0x00` | `EVT_MASK` | RW | Event được phép đánh thức core |
| `0x04` | `EVT_MASK_AND` | W | `mask &= ~wdata` (clear bit) |
| `0x08` | `EVT_MASK_OR` | W | `mask \|= wdata` (set bit) |
| `0x0C` | `IRQ_MASK` | RW | Event sinh IRQ |
| `0x10` | `IRQ_MASK_AND` | W | Clear bit |
| `0x14` | `IRQ_MASK_OR` | W | Set bit |
| `0x18` | `STATUS` | R | `[0]` = `core_clock_en` |
| `0x1C` | `BUFFER` | R | Event buffer thô |
| `0x20` | `BUFFER_MASKED` | R | `buffer & EVT_MASK` |
| `0x24` | `BUFFER_IRQ_MASKED` | R | `buffer & IRQ_MASK` |
| `0x28` | `BUFFER_CLEAR` | W | `buffer &= ~wdata` |
| `0x2C` | `SW_EVT_MASK` | RW | Mask core đích khi core này phát SW event |
| `0x30` / `0x34` | `SW_EVT_MASK_AND` / `_OR` | W | |
| `0x38` | `EVENT_WAIT` | R | Ngủ tới khi `BUFFER_MASKED ≠ 0`; trả `BUFFER_MASKED` |
| `0x3C` | `EVENT_WAIT_CLEAR` | R | Như trên, sau đó xóa các bit đã trả về |

Reset: tất cả = 0.

### 5.4 Clock gating FSM (`event_unit_core`)

| State | Ý nghĩa | Chuyển trạng thái |
|---|---|---|
| `ACTIVE` | Core chạy | Đọc register sleep: nếu đang có IRQ hoặc debug → `IRQ_WHILE_SLEEP`; nếu `BUFFER_MASKED = 0` và `core_busy_i = 0` → `SLEEP`; nếu đã có event → trả ngay |
| `SLEEP` | `core_clock_en_o = 0`, giữ `gnt`, chưa trả `r_valid` | Event không mask → `ACTIVE` (trả dữ liệu); IRQ/debug → `IRQ_WHILE_SLEEP` |
| `IRQ_WHILE_SLEEP` | Bật clock để core xử lý IRQ, hủy load đang chờ (không cấp `gnt`) | Hết IRQ → `ACTIVE`; core thực hiện lại lệnh load sau khi `mret` |

### 5.5 HW barrier (offset trong nhóm barrier j)

| Offset | Name | R/W | Mô tả |
|---|---|---|---|
| `0x00` | `TRIGGER_MASK` | RW | Tập core phải tới barrier |
| `0x04` | `STATUS` | R | Core đã tới |
| `0x0C` | `TARGET_MASK` | RW | Core nhận event khi barrier xong |
| `0x10` | `TRIGGER` | W | Đánh dấu core (theo `wdata`) đã tới |
| `0x14` | `TRIGGER_SELF` | R/W (direct) | Đánh dấu chính core gọi |
| `0x18` | `TRIGGER_WAIT` | R (direct) | Trigger self + ngủ |
| `0x1C` | `TRIGGER_WAIT_CLEAR` | R (direct) | Trigger self + ngủ + xóa event |

Barrier hoàn tất khi `TRIGGER_MASK ≠ 0` và `STATUS == TRIGGER_MASK`. Khi đó phát event bit 16 tới `TARGET_MASK` và tự reset `STATUS`.

### 5.6 HW dispatch (direct link `0x080`)
| Offset | Access | Mô tả |
|---|---|---|
| `0x080` | R | Pop value tiếp theo của FIFO dành cho core này (core ngủ nếu chưa có value) |
| `0x080` | W | Push value vào FIFO; value gắn với team hiện hành |
| `0x084` | W | Cấu hình team (mask core nhận các value push sau đó) |

Mỗi value chỉ được core trong team đọc. Core ngoài team tự bỏ qua value. Khi có value hợp lệ, core nhận event bit 18.

### 5.7 HW mutex (direct link `0x0C0`)
- **Đọc** = xin lock. Nếu mutex rảnh: lock ngay và trả message. Nếu đang bị khóa: core ngủ; khi được cấp (ff1 trong số core chờ) thì nhận event bit 17 và trả message.
- **Ghi** = unlock, kèm message 32-bit truyền cho core lấy lock tiếp theo.

## 6. Interfaces (`event_unit_top`)

| Signal | Dir | Ghi chú |
|---|---|---|
| `clk_i`, `rst_ni`, `test_mode_i` | in | `cluster_clk` |
| `acc_events_i[8][4]`, `dma_events_i[8][2]`, `timer_events_i[8][2]`, `cluster_events_i[8][32]` | in | Pulse |
| `core_irq_req_o[8]`, `core_irq_id_o[8][5]`, `core_irq_ack_i[8]`, `core_irq_ack_id_i[8][5]` | | IRQ handshake RI5CY |
| `dbg_req_i[8]` → `core_dbg_req_o[8]` | | Pass-through, đánh thức core |
| `core_busy_i[8]` | in | Không vào `SLEEP` khi core còn bận |
| `core_clock_en_o[8]` | out | Tới clock gate của `core_region` |
| `speriph_slave` | slave | Periph xbar |
| `eu_direct_link[8]` | slave | Từ `periph_demux` |
| `soc_periph_evt_{valid_i, ready_o, data_i[7:0]}` | | Từ `cdc_fifo_gray_dst` |
| `message_master` | master | Không dùng |

## 7. Software sequences

### 7.1 Chờ DMA của chính core
```c
EU_EVT_MASK_OR  = 1 << 8;          // 0x1020_7C08: cho phép event DMA đánh thức
(void) EU_EVENT_WAIT_CLEAR;        // 0x1020_7C3C: ngủ, tỉnh khi DMA xong, tự xóa bit 8
```

### 7.2 Barrier cho 8 core
```c
// Một lần, do core 0 (hoặc FC):
BARR0_TRIGGER_MASK = 0xFF;          // 0x1020_0C00 (periph) hoặc 0x1020_7E00 (direct)
BARR0_TARGET_MASK  = 0xFF;
EU_EVT_MASK_OR     = 1 << 16;       // trên mỗi core
// Mỗi core khi tới barrier:
(void) BARR0_TRIGGER_WAIT_CLEAR;    // 0x1020_7E1C
```

### 7.3 Nhận SoC event (FC gửi qua `soc_event_generator`)
Bật bit 27 trong `EVT_MASK` hoặc `IRQ_MASK`, sau đó đọc `0x1020_0F00` (SoC FIFO) cho tới khi `[31] = 0`.

## 8. Clock / Reset / CDC
- Mọi logic chạy trên `cluster_clk`. Khi `test_mode_i = 1`, clock gating bị bypass.
- SoC event đã qua `cdc_fifo_gray_dst` trước khi vào `soc_periph_fifo`; tín hiệu `ready_o` dùng làm backpressure.
- `core_clock_en_o` là enable cho clock gate cell (ICG) trong `core_region`. Cần STA cho path từ EU tới enable của ICG.

## 9. Verification
| ID | Mục tiêu | Phương pháp |
|---|---|---|
| V1 | Set/clear/OR/AND trên mọi mask | Register test |
| V2 | Sleep/wake bằng từng nguồn event (§4) | Directed, đo latency wake-up |
| V3 | IRQ trong lúc ngủ (`IRQ_WHILE_SLEEP`), load được thực hiện lại sau `mret` | Directed + SVA không có `gnt` mà thiếu `r_valid` |
| V4 | Barrier: nhiều barrier đồng thời, trigger mask một phần | Random |
| V5 | Mutex: 8 core tranh chấp, truyền message đúng | Stress, scoreboard |
| V6 | Dispatch: team mask, FIFO đầy | Directed |
| V7 | SoC FIFO đầy → backpressure; đọc khi rỗng trả `[31] = 0` | Directed |
| V8 | Truy cập vùng inter-cluster → treo (L1) | Xác nhận và ghi vào errata |
| V9 | Debug request đánh thức core đang ngủ | Directed |

## 10. Open issues
| ID | Nội dung |
|---|---|
| O1 | L1: nên trả error response thay vì treo bus |
| O2 | Xác nhận offset barrier `0x08` (không có register) để firmware tránh dùng |
