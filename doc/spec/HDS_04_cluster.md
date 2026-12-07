# HDS-04 — Cluster Domain (`cluster_domain` / `pulp_cluster`)

| Mục | Giá trị |
|---|---|
| Tài liệu | HDS_04_cluster |
| Phiên bản | 0.1 (draft) |
| Module | `cluster_domain` → `pulp_cluster` |
| Source | `rtl/pulp/cluster_domain.sv`; `pulp_cluster` @ `db2e173` (`rtl/*.sv`, `packages/pulp_cluster_package.sv`); IP `cluster_peripherals` 2.1.0, `event_unit_flex` 1.4.1, `mchan` 1.2.3, `hier-icache`, `hci` 1.0.8 |
| Tài liệu cha | [HAS_pulp.md](HAS_pulp.md) |

## 1. Overview

### 1.1 Mô tả
`pulp_cluster` là cụm tính toán song song gồm 8 core RISC-V. Các core chia sẻ:
- L1 TCDM 64 KiB, truy cập 1 cycle khi không xung đột bank;
- hierarchical I-cache;
- 2 FPU (shared FPU);
- DMA (MCHAN) và HWPE.

Cluster nối với SoC qua 2 cổng AXI bất đồng bộ:
- **C2S (Cluster-to-SoC):** master 64-bit, dùng khi core/DMA truy cập L2 và peripheral;
- **S2C (SoC-to-Cluster):** slave 32-bit, dùng khi FC/debug truy cập TCDM và cluster peripheral.

`cluster_domain.sv` chỉ là wrapper chuyển parameter.

### 1.2 Features
| # | Feature | Giá trị |
|---|---|---|
| F1 | Core | 8 × CV32E40P (`CORE_TYPE_CL=0`), `PULP_CLUSTER=1` (có event-load / clock gating qua EU) |
| F2 | FPU | `CLUST_FPU=1`, `CLUST_FP_DIVSQRT=1`, `CLUST_SHARED_FP=2`, `CLUST_SHARED_FP_DIVSQRT=2`, `shared_fpu_cluster` (do define `SHARED_FPU_CLUSTER`) |
| F3 | TCDM | 64 KiB, 16 bank × 4 KiB, word-interleaved, `TEST_SET_BIT=20` (alias test-and-set) |
| F4 | Interconnect | HCI (Heterogeneous Cluster Interconnect): log interconnect cho core + DMA + 4 ext port; shallow port 4×32-bit cho HWPE |
| F5 | I-cache | `PRIVATE_ICACHE` → `icache_hier_top`: L0/L1 private mỗi core + L1.5 shared, 4 KiB, 4-way, `NB_CACHE_BANKS=2`, line 128-bit |
| F6 | DMA | `dmac_wrap` (MCHAN), `NB_DMAS=4` port TCDM, `NB_CTRLS=10` (8 core + cluster + FC), `NB_TRANSFERS=16`, `NB_OUTSND_BURSTS=8`. Chi tiết: [HDS_06](HDS_06_mchan.md) |
| F7 | HWPE | `hwpe_subsystem` (MAC engine), `NB_HWPE_PORTS=4` |
| F8 | Event Unit | `event_unit_flex`: barrier, mutex, dispatch, SW event, clock gating core khi sleep. Chi tiết: [HDS_07](HDS_07_event_unit.md) |
| F9 | Boot | `BOOT_ADDR=0x1C00_0000` (reset value của `cluster_control_unit.BOOT_ADDR[i]`). FC phải ghi `BOOT_ADDR[i]` và `FETCH_EN` qua AXI; tín hiệu boot/fetch từ SoC không được nối. Chi tiết: [HDS_08](HDS_08_cluster_control_unit.md) |
| F10 | Cluster clock gate | `cluster_clock_gate` theo `busy` / EU |

### 1.3 Limitations
- `AXI_ADDR_WIDTH` phải bằng 32 (`cluster_bus_wrap.sv:65`).
- `AXI_ID_IN_WIDTH ≥ 1 + clog2(NB_CACHE_BANKS)` (`pulp_cluster.sv:242`).
- `SPER_DECOMP_ID` (8) chưa dùng, bị nối đất.
- Top-level gán `dma_pe_irq_valid` và `pf_evt_valid` phía SoC = 0, nên các tín hiệu này không có tác dụng.

## 2. Parameters (giá trị từ `pulp.sv`)

| Parameter | Giá trị | Mô tả |
|---|---|---|
| `NB_CORES` | 8 | |
| `NB_HWPE_PORTS` | 4 | |
| `NB_DMAS` | 4 | |
| `NB_MPERIPHS` / `NB_SPERIPHS` | 1 / 10 | Master / slave của periph xbar |
| `TCDM_SIZE` / `NB_TCDM_BANKS` | 64 KiB / 16 | `TCDM_NUM_ROWS = 1024` |
| `L2_SIZE` | 512 KiB | Dùng cho icache / addr |
| `SET_ASSOCIATIVE` / `CACHE_LINE` / `CACHE_SIZE` / `ICACHE_DATA_WIDTH` | 4 / 1 / 4096 / 128 | |
| `SHARED_ICACHE` / `L0_BUFFER_FEATURE` / `MULTICAST_FEATURE` / `DIRECT_MAPPED_FEATURE` | ENABLED / DISABLED / DISABLED / DISABLED | |
| `ROM_BOOT_ADDR` / `BOOT_ADDR` | `0x1A00_0000` / `0x1C00_0000` | |
| `INSTR_RDATA_WIDTH` | 32 | |
| `AXI_DATA_S2C_WIDTH` / `AXI_DATA_C2S_WIDTH` | 32 / 64 | |
| `AXI_ID_IN_WIDTH` / `AXI_ID_OUT_WIDTH` | 5 / 7 | |
| `DC_SLICE_BUFFER_WIDTH` / `LOG_DEPTH` | 8 / 3 | |
| `CLUSTER_ALIAS_BASE` | `12'h000` | Vùng alias `0x0000_0000` |
| `PE_ROUTING_LSB` / `MSB` | 10 / 13 | Bit chọn cluster peripheral |
| `TEST_SET_BIT` | 20 | |

## 3. Block diagram

![Sơ đồ khối pulp_cluster](diagrams/hds04_cluster.svg)

*Nguồn: [diagrams/hds04_cluster.drawio](diagrams/hds04_cluster.drawio)*

## 4. Cluster address map (cluster 0, `cluster_base = 0x1000_0000 + (cluster_id << 22)`)

| Vùng | Địa chỉ | Đích | Ghi chú |
|---|---|---|---|
| TCDM | `0x1000_0000–0x1000_FFFF` | `tcdm_banks_wrap` | 1 cycle |
| TCDM test-and-set | `0x1010_0000–0x1010_FFFF` | TCDM (bit 20 = 1) | Load trả giá trị cũ và ghi `0xFFFF_FFFF` (atomic lock) |
| Cluster peripherals | `0x1020_0000–0x1020_3FFF` | `xbar_pe_wrap` → `cluster_peripherals` | |
| Alias | `0x0000_0000–0x003F_FFFF` | Cluster hiện hành | Chỉ có nghĩa với core trong cluster |
| Khác (L2, ROM, APB, …) | `0x1A00_0000–0x1FFF_FFFF` | `per2axi` → AXI C2S | |

`cluster_bus_defines.sv`: `NB_SLAVE=4`, `NB_MASTER=3`. Master 0 = `0x1000_0000–0x101F_FFFF` (TCDM qua `axi2mem`), Master 1 = `0x1020_0000–0x103F_FFFF` (peripheral qua `axi2per`), Master 2 = `0x1A00_0000–0x1FFF_FFFF` (SoC).

### 4.1 Cluster peripherals (`addr[13:10]` = slave ID, mỗi slot 1 KiB)

| ID | Name | Địa chỉ | Module |
|---|---|---|---|
| 0 | EOC / cluster control | `0x1020_0000` | `cluster_control_unit` (fetch enable từng core, boot addr, EOC); xem [HDS_08](HDS_08_cluster_control_unit.md) |
| 1 | Timer | `0x1020_0400` | `cluster_timer_wrap` (`timer_unit`) |
| 2–3 | Event Unit | `0x1020_0800` | `event_unit_top` (`event_unit_flex`); 2 slot được gộp vào 1 port; xem [HDS_07](HDS_07_event_unit.md) |
| 4 | HWPE | `0x1020_1000` | `hwpe_subsystem` config |
| 5 | I-cache ctrl | `0x1020_1400` | `hier_icache_ctrl_unit_wrap` (enable, flush, stat) |
| 6 | DMA (cluster) | `0x1020_1800` | MCHAN ctrl port 0 |
| 7 | DMA (FC) | `0x1020_1C00` | MCHAN ctrl port 1 |
| 8 | Decomp | `0x1020_2000` | Không dùng |
| 9 | External | `0x1020_2400` | Truy cập trực tiếp vào slot này bị `xbar_pe_wrap` chuyển sang error slave (tránh vòng lặp địa chỉ) |
| 10 | Error | — | Địa chỉ không hợp lệ |

Ngoài ra `core_demux` có "demux peripheral", truy cập trực tiếp không qua xbar để giảm latency (`core_demux.sv:394`, `periph_demux.sv`): MCHAN tại `0x1020_7800` (`addr[13:10]=1110`), EU tại `0x1020_7C00` (`addr[13:10]=1111`). Mỗi core chỉ thấy port của chính mình.

## 5. Sub-blocks

### 5.1 `core_region` (×8)
- `riscv_core` (hoặc `ibex_core`), `cluster_clock_gating` (core clock gate do EU điều khiển).
- `core_demux`: chia data request thành 3 hướng: TCDM (`addr[31:21]==0x080` hoặc alias), demux periph (EU/MCHAN), và periph xbar/AXI.
- `periph_demux`: chia request periph giữa EU/DMA demux port.
- Instruction: core → `icache_hier_top` (L1 private) → L1.5 shared → AXI C2S.

### 5.2 Cluster interconnect (`cluster_interconnect_wrap.sv`)
- `hci_interconnect` với `N_CORE=8`, `N_DMA=4`, `N_EXT=4` (từ `axi2mem`), `N_HWPE=1`, `N_MEM=16`.
- Arbitration: round-robin trong log interconnect. HWPE (shallow, 128-bit) và LIC dùng chung bank qua `hci` priority/arbiter.

### 5.3 TCDM (`tcdm_banks_wrap.sv`)
16 bank SRAM 1024 × 32-bit (`tc_sram` / SCM khi `SCM_IMPLEMENTED`). Bank = `addr[5:2]`, row = `addr[15:6]`.

### 5.4 DMA (`dmac_wrap` → MCHAN)
- 10 control port: 8 port riêng của core (demux), 1 port cluster, 1 port FC. Mỗi port có queue riêng. Xem [HDS_06](HDS_06_mchan.md).
- TCDM side: 4 port 32-bit. Ext side: AXI 64-bit qua `cluster_bus_wrap`.
- Event: `dma_events[1:0]` mỗi core (bit 9:8 trong event map), `dma_pe_evt` gửi sang FC.

### 5.5 Event Unit (`event_unit_flex`)
Event map 32 bit mỗi core (`cluster_event_map.sv`):

| Bit | Nguồn |
|---|---|
| 7:0 | SW event |
| 9:8 | DMA |
| 11:10 | Timer |
| 15:12 | Accelerator (HWPE) |
| 16 / 17 / 18 | Barrier / Mutex / Dispatch |
| 23:22 | Cluster event từ SoC (async FIFO) |
| 27 | Periph FIFO event |

Core gọi `p.elw` (event load word) tới EU → core bị clock-gate tới khi có event (sleep tiết kiệm năng lượng).

### 5.6 AXI bridges
| Bridge | Từ → Đến | Ghi chú |
|---|---|---|
| `per2axi_wrap` | Core periph request → AXI (cluster bus) | Truy cập L2/SoC |
| `axi2mem_wrap` | AXI (từ SoC) → TCDM 4 port | FC/debug ghi TCDM |
| `axi2per_wrap` | AXI → periph xbar | FC cấu hình EU, DMA (FC port) |
| `axi_dw_converter_intf` | 32 ↔ 64 bit | Phía S2C |
| `axi_cdc_src` / `axi_cdc_dst` | Cluster ↔ SoC | Gray FIFO 8 entry |

## 6. Interfaces (`pulp_cluster`)

| Group | Signals | Dir | Ghi chú |
|---|---|---|---|
| Clock/Reset | `clk_i`, `rst_ni`, `ref_clk_i` | in | `ref_clk` = RTC cho timer |
| Control | `pmu_mem_pwdn_i`, `base_addr_i`, `test_mode_i`, `en_sa_boot_i`, `cluster_id_i[5:0]`, `fetch_en_i`, `boot_addr_i` (via soc), `busy_o`, `eoc_o` | | `cluster_id = 0` |
| Debug | `dbg_irq_valid_i[NB_CORES-1:0]` | in | Halt request từ DM |
| Events SoC→CL | `async_cluster_events_{wptr_i, rptr_o, data_i}` | | |
| Events CL→SoC | `dma_pe_evt_{valid_o, ack_i}`, `dma_pe_irq_{valid_o, ack_i}`, `pf_evt_{valid_o, ack_i}` | | Edge propagator |
| AXI S2C (slave) | `async_data_slave_{aw,w,b,ar,r}_*` | | 32-bit |
| AXI C2S (master) | `async_data_master_{aw,w,b,ar,r}_*` | | 64-bit |

## 7. Clock / Reset / Power
- `clk_i` = `cluster_clk` từ FLL CLUSTER (sinh tại SoC).
- `cluster_clock_gate`: gate toàn cluster khi `cluster_cg_en` (shift 4-tap `r_clockgate`), với `test_mode_i` bypass.
- Mỗi core có clock gate riêng do EU điều khiển.
- `rstgen_i`: đồng bộ `rst_ni` theo `clk_i`.
- Power: SoC điều khiển `cluster_pow`/`cluster_byp` (HDS_03 §6). Chưa có UPF.

## 8. Software programming (khởi động cluster từ FC)
1. FC cấu hình FLL CLUSTER (`0x1A10_0000`).
2. Ghi `apb_soc_ctrl.CLUSTER_CTRL` (`0x1A10_4070`): `pow=1`, `byp=0`, `rstn=1`. Bit `fetch_en` và `CLUSTER_BOOT_ADDR0/1` của SoC **không có tác dụng**, vì `cluster_domain` gán `fetch_en_i = 0`.
3. Ghi `BOOT_ADDR[i]` của `cluster_control_unit` (`0x1020_0040 + 4·i`).
4. Ghi `FETCH_EN` (`0x1020_0008`) = `0xFF`.
5. Core 0 (master) dispatch công việc qua EU dispatch (`0x1020_7C80`); các core khác chờ bằng `p.elw` trên EU.
6. Khi xong, cluster báo qua `EOC` (`0x1020_0000`), DMA FC event, hoặc `CORESTATUS`.

## 9. Verification
| ID | Mục tiêu | Phương pháp |
|---|---|---|
| V1 | TCDM bank conflict, fairness round-robin | Random stress, SVA starvation |
| V2 | Test-and-set atomic | Multi-core directed |
| V3 | DMA L2 ↔ TCDM 1D/2D, nhiều queue đồng thời | Regression `tests/` |
| V4 | Barrier / mutex / dispatch EU | Directed parallel test |
| V5 | I-cache hit/miss, flush, stat counters | Directed + perf |
| V6 | AXI CDC với tỉ lệ clock ngẫu nhiên | AXI VIP |
| V7 | Alias `0x0000_0000` | Directed |
| V8 | Clock gating: cluster không mất transaction khi gate | SVA |

## 10. Open issues
| ID | Nội dung |
|---|---|
| O2 | Xác nhận công thức bank/row TCDM khi có HWPE shallow port |
