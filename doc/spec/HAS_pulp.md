# PULP — Hardware Architecture Specification (HAS)

| Mục | Giá trị |
|---|---|
| Tài liệu | HAS_pulp |
| Phiên bản | 0.2 (draft, bổ sung đủ các mục theo template VLSIT) |
| Ngày | 2026-12-09 |
| Phạm vi source | `pulp` @ `b6ae547`, `pulp_soc` v3.0.1, `pulp_cluster` @ `db2e173` |
| Template tham chiếu | VLSIT `spec_template/VLSIT_ASIC_IP_Design_Specification_Template.md` (§1–§22) |
| Trạng thái | Draft — cần review của kỹ sư thiết kế |

> **Quy ước:** Tài liệu viết bằng tiếng Việt và giữ nguyên thuật ngữ kỹ thuật tiếng Anh. Mỗi thông tin đều có tham chiếu tới file source (`file:line` hoặc tên module). Những mục chưa xác nhận được từ source được đánh dấu **[TBD]** (To Be Determined: chưa xác định). Số mục trong tài liệu này trùng với số mục của template; mục nào chi tiết ở cấp block thì HAS chỉ tóm tắt và dẫn chiếu tới HDS.

## Document map

| Tài liệu | Phạm vi |
|---|---|
| **HAS_pulp.md** (tài liệu này) | Kiến trúc toàn hệ thống |
| [HDS_01_top_safe_domain.md](HDS_01_top_safe_domain.md) | `pulp` top-level, `pad_frame`, `safe_domain`, `pad_control` |
| [HDS_02_soc_domain.md](HDS_02_soc_domain.md) | `soc_domain` / `pulp_soc`: FC, SoC interconnect, L2, Boot ROM, clock/reset |
| [HDS_03_soc_peripherals.md](HDS_03_soc_peripherals.md) | `soc_peripherals`: APB node, uDMA, SoC control, timer, event |
| [HDS_04_cluster.md](HDS_04_cluster.md) | `cluster_domain` / `pulp_cluster` |
| [HDS_05_debug.md](HDS_05_debug.md) | Debug subsystem: JTAG, RISC-V Debug Module |
| [HDS_06_mchan.md](HDS_06_mchan.md) | Cluster DMA (MCHAN) |
| [HDS_07_event_unit.md](HDS_07_event_unit.md) | Cluster Event Unit |
| [HDS_08_cluster_control_unit.md](HDS_08_cluster_control_unit.md) | Cluster Control Unit |
| [diagrams/](diagrams/) | Sơ đồ `.drawio` (sửa được) và `.svg`/`.png` (hiển thị) |

---

## 1. Mục đích, phạm vi và bối cảnh sản phẩm

### 1.1 Mục đích và phạm vi
Tài liệu mô tả kiến trúc phần cứng của **PULP** (Parallel Ultra-Low-Power platform). Đây là SoC (System-on-Chip) gồm:
- một **Fabric Controller (FC)**: lõi RISC-V đơn, điều khiển hệ thống và I/O;
- một **cluster** 8 lõi RISC-V, chia sẻ bộ nhớ L1 (TCDM: Tightly-Coupled Data Memory), dùng để tăng tốc tính toán song song.

Đối tượng đọc: kỹ sư kiến trúc, RTL design, DV (Design Verification), firmware và PD (Physical Design).

- **Trong phạm vi:** cấu trúc phân cấp, các domain, memory map, bus, clock/reset, interrupt/event, boot, debug, các yêu cầu cấp hệ thống và chiến lược verification.
- **Ngoài phạm vi:** chi tiết micro-architecture của core RISC-V (CV32E40P/Ibex), FPU (fpnew), và các IP lá (`common_cells`, `axi`). Các IP này chỉ được tham chiếu.

### 1.2 Deployment assumptions

| ID | Giả định | Nguồn |
|---|---|---|
| D1 | Hai target: **ASIC** (mặc định, có FLL `gf22_FLL`, pad cell, SRAM macro) và **FPGA** (define `PULP_FPGA_EMUL`, board Xilinx VCU118 / ZCU102) | `pulp.sv`, `fpga/` |
| D2 | Trên FPGA, `soc_clk` và `cluster_clk` mặc định 20 MHz (`FC_CLK_PERIOD_NS = CL_CLK_PERIOD_NS = 50`), `per_clk` 10 MHz (`PER_CLK_PERIOD_NS = 100`), `slow_clk` ≈ 32,768 kHz (`SLOW_CLK_PERIOD_NS = 30517`) | `fpga/pulp/ips/xilinx_clk_mngr/tcl/run.tcl`, `xilinx_slow_clk_mngr/tcl/run.tcl` |
| D3 | Tần số mục tiêu ASIC và công nghệ: **[TBD]** (repo không chứa SDC cho ASIC) | — |
| D4 | Phần mềm chạy trên PULP-SDK / pulp-runtime; boot ROM firmware được cung cấp dạng `boot_code.cde` | `rtl/tb`, `boot_rom` |
| D5 | Bộ nhớ ngoài (HyperRAM/HyperFlash, SPI flash) nằm ngoài chip, truy cập qua uDMA | `udma_subsystem.sv` |

### 1.3 Feature summary

| # | Feature | Giá trị mặc định | Nguồn |
|---|---|---|---|
| F1 | FC core | CV32E40P (RI5CY), RV32IMC + Zfinx (FPU dùng integer RF) + Xpulp | `pulp.sv` `CORE_TYPE_FC=0`, `USE_FPU=1` |
| F2 | Cluster | 8 core, `NB_CORES=8` | `pulp_soc_defines.sv` |
| F3 | L1 TCDM | 64 KiB, 16 bank | `pulp.sv` `cluster_domain` param |
| F4 | L2 SRAM | 512 KiB interleaved (4 bank) + 2 × 32 KiB private | `pulp_soc.sv`, `soc_mem_map.svh` |
| F5 | Boot ROM | 8K × 32-bit tại `0x1A00_0000` | `pulp_soc.sv` `ROM_ADDR_WIDTH=13` |
| F6 | I-cache cluster | Hierarchical, 4 KiB, 4-way, shared | `pulp.sv` `SHARED_ICACHE="ENABLED"` |
| F7 | Cluster DMA | MCHAN, 4 DMA port | `NB_DMAS=4` |
| F8 | HWPE | FC HWPE và cluster HWPE (MAC engine) | `USE_HWPE=1`, `USE_HWPE_CL=1` |
| F9 | Shared FPU cluster | 2 FPU chia sẻ cho 8 core | `CLUST_SHARED_FP=2` |
| F10 | I/O peripheral (uDMA) | 1×QSPI, 1×UART, 2×I2C, 1×I2S, 1×Camera, 1×SDIO, 1×HyperBus, 1×filter | `pulp.sv`, `udma_subsystem.sv` |
| F11 | GPIO | 32 pad GPIO | `pad_gpios[31:0]` |
| F12 | Clock | 3 FLL (Frequency-Locked Loop): SoC, PER, CLUSTER | `soc_clk_rst_gen.sv` |
| F13 | Debug | RISC-V Debug Spec 0.13 (`riscv-dbg` 0.4.1) + PULP TAP | `pulp_soc.sv` |
| F14 | SoC ↔ Cluster | AXI4 bất đồng bộ (CDC: Clock Domain Crossing), C2S 64-bit, S2C 32-bit | `pulp.sv` localparam |

### 1.4 Ứng dụng thực tế của các feature
Edge AI/ML inference, xử lý tín hiệu (audio, image) năng lượng thấp, sensor hub. Cluster đa lõi chạy các kernel song song (F2, F3, F7, F9); FC xử lý I/O và điều khiển (F1, F10), có thể power-gate cluster khi không dùng (`cluster_pow_o`). Camera interface và I2S (F10) phục vụ thu dữ liệu ảnh và âm thanh trực tiếp vào L2 mà không cần CPU.

## 2. Normative references và quy tắc ưu tiên

### 2.1 Normative references

| Ref | Tài liệu | Áp dụng |
|---|---|---|
| R1 | AMBA AXI4 (ARM IHI 0022) | SoC ↔ Cluster, cluster bus |
| R2 | AMBA APB (ARM IHI 0024) | SoC peripheral bus |
| R3 | RISC-V Unprivileged / Privileged ISA | FC và cluster core |
| R4 | RISC-V External Debug Support 0.13.2 | Debug Module |
| R5 | IEEE 1149.1 (JTAG) | Debug transport |
| R6 | PULP README / source code | Source of truth |

### 2.2 Source of truth và xử lý mâu thuẫn
1. RTL tại commit ghi trên trang đầu là nguồn cao nhất.
2. Khi tài liệu và RTL không khớp nhau, RTL được ưu tiên và tài liệu phải sửa theo; mâu thuẫn được ghi vào §20 với ID `Ox`.
3. Khi HAS và HDS không khớp nhau, HDS (chi tiết hơn, gần RTL hơn) được ưu tiên cho phạm vi block đó.
4. Giá trị parameter lấy theo giá trị **được truyền khi instantiate** trong PULP, không theo giá trị mặc định của IP.

### 2.3 Compliance declaration

| Chuẩn | Mức tuân thủ | Ghi chú |
|---|---|---|
| AXI4 (R1) | Tuân thủ ở biên SoC ↔ cluster; không dùng QoS/region | MCHAN bỏ qua error response (HDS_06 L5) |
| APB (R2) | APB v2 (có `PREADY`, `PSLVERR`) | Một số slave gán cứng `PSLVERR = 0` (§12) |
| RISC-V ISA (R3) | RV32IMC + Xpulp; FC thêm Zfinx (không phải F chuẩn) | Xpulp là extension riêng của PULP |
| RISC-V Debug 0.13.2 (R4) | Tuân thủ (`riscv-dbg` 0.4.1) | Có thêm PULP TAP riêng, ngoài chuẩn |
| IEEE 1149.1 (R5) | TAP controller chuẩn, 2 TAP nối daisy-chain | Không có boundary scan **[TBD]** |

## 3. Requirements và traceability

Requirement cấp hệ thống, ký hiệu `REQ-SYS-xx`. Requirement cấp block nằm trong HDS tương ứng. Cột "Verify" tham chiếu §15 và §19.

| ID | Requirement | Nguồn / căn cứ | Verify |
|---|---|---|---|
| REQ-SYS-01 | FC phải bắt đầu fetch tại `0x1A00_0080` (Boot ROM) ngay sau khi `soc_rstn` được deassert | `pulp.sv` (`fc_fetch_en_i = 1`), `apb_soc_ctrl` | V-SYS-01 |
| REQ-SYS-02 | Memory map phải giải mã đúng như §11.1; địa chỉ không thuộc vùng nào phải trả lỗi, không treo bus | `soc_interconnect.sv`, `tcdm_error_slave` | V-SYS-02 |
| REQ-SYS-03 | Mọi master SoC (FC, uDMA, debug, cluster C2S) phải truy cập được L2 interleaved và private | §5.3 | V-SYS-03 |
| REQ-SYS-04 | FC phải bật được cluster theo trình tự ở §10.1 (FLL → `CLUSTER_CTRL` → `FETCH_EN`) | `apb_soc_ctrl`, `cluster_control_unit` | V-SYS-04 |
| REQ-SYS-05 | Truyền dữ liệu SoC ↔ cluster phải đúng khi `soc_clk` và `cluster_clk` bất đồng bộ với tỉ lệ bất kỳ | `axi_cdc_src/dst` | V-SYS-05 |
| REQ-SYS-06 | Event uDMA, timer, GPIO phải tới được FC (IRQ) và cluster (event 8-bit) | `soc_event_generator` | V-SYS-06 |
| REQ-SYS-07 | Debugger qua JTAG phải halt, đọc/ghi bộ nhớ, resume được FC và từng cluster core | `dm_top`, `dmi_jtag` | V-SYS-07 |
| REQ-SYS-08 | Có thể chọn bypass FLL bằng `ref_clk` mà không cần phần mềm (qua PULP TAP) | `sel_fll_clk` | V-SYS-08 |
| REQ-SYS-09 | Cluster DMA phải chuyển dữ liệu giữa TCDM và L2 song song với tính toán của core | MCHAN | V-SYS-09 |
| REQ-SYS-10 | Reset phải assert bất đồng bộ và deassert đồng bộ trong mỗi clock domain | `rstgen` | V-SYS-10 |

## 4. Features và configurations

Feature được liệt kê ở §1.3. Các cấu hình được hỗ trợ trong RTL:

| Cấu hình | Cách chọn | Ảnh hưởng |
|---|---|---|
| Core FC / cluster | `CORE_TYPE_FC`, `CORE_TYPE_CL` = 0/1/2 | CV32E40P, Ibex RV32IMC, Ibex RV32EC |
| FPU | `USE_FPU`, `CLUST_SHARED_FP`, `CLUST_FP_DIVSQRT` | FPU FC; số FPU chia sẻ trong cluster |
| HWPE | `USE_HWPE`, `USE_HWPE_CL` | Có hoặc không có accelerator |
| I-cache | `SHARED_ICACHE` | Hierarchical shared hoặc private |
| Target | define `PULP_FPGA_EMUL` | Thay FLL bằng `fpga_clk_gen`, pad bằng model FPGA, ROM bằng FPGA ROM |
| Mô phỏng | define `SYNTHESIS` không bật | stdout slave in ký tự ra console mô phỏng |

Cấu hình được kiểm chứng (default): `CORE_TYPE_FC = CORE_TYPE_CL = 0`, `USE_FPU = 1`, `USE_HWPE = USE_HWPE_CL = 1`, ASIC. Các tổ hợp khác chưa được kiểm chứng trong tài liệu này **[TBD]**.

## 5. Architecture

### 5.1 Overview và trách nhiệm các block

| Domain | Vai trò | Clock | Reset | HDS |
|---|---|---|---|---|
| Pad ring | Chuyển đổi tín hiệu chip ↔ core, pull, OEN | — | — | HDS_01 |
| `safe_domain` | Always-on: pad mux/cfg, reset synchronizer, slow clock | `ref_clk` | `pad_reset_n` | HDS_01 |
| `soc_domain` | FC, L2, interconnect, peripheral, sinh clock | `soc_clk`, `per_clk` | `soc_rstn` | HDS_02, HDS_03 |
| `cluster_domain` | Tính toán song song 8 core | `cluster_clk` | `cluster_rstn` | HDS_04 |

### 5.2 Block diagram

![Sơ đồ khối top-level PULP](diagrams/has_pulp_top.svg)

*Nguồn: [diagrams/has_pulp_top.drawio](diagrams/has_pulp_top.drawio)*

Phân cấp RTL xem §14.2.

### 5.3 Transaction và dataflow

| Master | Bus | Đích được phép |
|---|---|---|
| FC instr, FC data | TCDM (LINT) 32-bit | L2, ROM, AXI (cluster), APB |
| uDMA RX, uDMA TX | TCDM 32-bit | L2 (`L2_ADDR_WIDTH=19`) |
| Debug (`lint_jtag_wrap` / DM SBA) | TCDM 32-bit | Toàn bộ |
| FC HWPE (`NB_HWPE_PORTS=4`) | TCDM 32-bit | L2 |
| Cluster → SoC | AXI4 64-bit → `axi64_2_lint32_wrap` → 4 port TCDM | L2, ROM, APB |
| SoC → Cluster | `lint2axi` → `axi_xbar` → AXI4 32-bit | Cluster |

`pkg_soc_interconnect`: `NR_SOC_TCDM_MASTER_PORTS = 5` (FC instr, FC data, uDMA RX, uDMA TX, debug) và `NR_CLUSTER_2_SOC_TCDM_MASTER_PORTS = 4`. Từ đó `AXI_ID_OUT_WIDTH = 1 + clog2(9) = 5`.

Trong `soc_interconnect`, mỗi master đi qua một `tcdm_demux` với 3 nhóm luật địa chỉ:
1. **contiguous_crossbar:** private bank 0/1 và Boot ROM;
2. **interleaved_crossbar:** L2 interleaved;
3. **AXI path** (`lint2axi` → `axi_xbar_intf`): cluster (`0x1000_0000`) và peripheral (`0x1A10_0000`). Peripheral đi tiếp qua AXI → AXI-Lite → APB.

Địa chỉ không khớp luật nào được trả lỗi bởi `tcdm_error_slave`.

**Dataflow điển hình** (xử lý ảnh từ camera):
1. uDMA camera ghi frame vào L2 (RX channel), phát event khi xong.
2. FC nhận IRQ, bật cluster và giao task.
3. Cluster core lập trình MCHAN chép tile từ L2 vào TCDM (AXI C2S → L2).
4. 8 core xử lý tile trong TCDM; MCHAN chép tile kế tiếp song song (double buffering).
5. Kết quả được MCHAN chép ngược về L2; cluster báo FC bằng event/EOC.

### 5.4 Invariants

| ID | Invariant |
|---|---|
| INV-01 | Mỗi giao dịch bus nhận đúng một response (kể cả lỗi); không có request bị bỏ mà không trả lời, trừ các ngoại lệ đã biết ở §12 |
| INV-02 | Mọi tín hiệu đi qua biên clock domain phải đi qua một cấu trúc CDC ở §7.2; không có đường nối trực tiếp |
| INV-03 | Phần mềm không truy cập cluster khi `cluster_pow_o = 0` hoặc `cluster_rstn = 0` (không có cơ chế chặn trong RTL) **[TBD: xác nhận hành vi bus khi cluster tắt]** |
| INV-04 | Thứ tự ghi từ một master tới cùng một slave được giữ nguyên |
| INV-05 | `safe_domain` luôn được cấp nguồn và clock khi chip đang chạy |

## 6. External interfaces và ports

### 6.1 Interface inventory

| Nhóm | Pad | Giao thức | Block xử lý |
|---|---|---|---|
| Clock / reset | `pad_xtal_in`, `pad_reset_n` | — | `safe_domain` |
| Boot | `pad_bootsel[1:0]` | Static | `apb_soc_ctrl` |
| Debug | `pad_jtag_tck/tms/tdi/tdo/trst` | IEEE 1149.1 | `dmi_jtag`, `jtag_tap_top` |
| Flash / RAM | QSPI, HyperBus | SPI, HyperBus | uDMA |
| Serial | UART, 2×I2C, I2S, SDIO | Tương ứng | uDMA |
| Camera | `pad_cam_*` | Parallel CPI | uDMA |
| GPIO | `pad_gpios[31:0]` (pad riêng; `pad_control` không thực hiện pad mux, xem HDS_01 L1) | — | `apb_gpio` |

### 6.2 Danh sách port đầy đủ
Danh sách port top-level và bảng pad mux xem [HDS_01 §5](HDS_01_top_safe_domain.md).

### 6.3 Protocol behavior
Hành vi giao thức của từng interface được mô tả trong HDS tương ứng: AXI SoC ↔ cluster (HDS_02, HDS_04), APB (HDS_03), JTAG/DMI (HDS_05), uDMA peripheral (HDS_03).

### 6.4 Interrupts và events

- **FC:** `apb_interrupt_cntrl` (FC EU, `0x1A10_9000`) gom IRQ từ timer, GPIO, `soc_event_generator`, cluster (`cluster_irq`).
- **SoC event:** `soc_event_generator` nhận event từ uDMA, timer, GPIO và SW event. Event được đẩy tới FC và tới cluster (qua async FIFO 8-bit).
- **Cluster:** `event_unit_flex` gom 32 event mỗi core (`cluster_event_map.sv`): `[7:0]` SW, `[9:8]` DMA, `[11:10]` timer, `[15:12]` accelerator, `16` barrier, `17` mutex, `18` dispatch, `[23:22]` cluster (SoC) event, `27` periph FIFO.

## 7. Clock, reset và power

![Cấu trúc clock và reset](diagrams/has_clock_reset.svg)

### 7.1 Clock domains

| Clock | Nguồn | Dùng cho |
|---|---|---|
| `ref_clk` | `pad_xtal_in` (FPGA: 32,768 kHz; ASIC: **[TBD]**) | `safe_domain`, FLL reference, timer |
| `slow_clk` | = `ref_clk` (ASIC); `fpga_slow_clk_gen` (FPGA) | Timer, RTC |
| `soc_clk` | FLL SoC hoặc bypass `ref_clk` | FC, L2, interconnect, APB |
| `per_clk` | FLL PER | Tầng giao tiếp ngoại vi của uDMA |
| `cluster_clk` | FLL CLUSTER (sinh trong SoC, gửi sang cluster) | `pulp_cluster` |
| `jtag_tck` | Pad | DTM, PULP TAP |

Bypass: `sel_fll_clk` (`pulp_clock_mux2`) chọn `ref_clk` thay cho output FLL. Tín hiệu này do PULP JTAG TAP (`sel_fll_clk_o`) điều khiển, và đọc lại được qua `REG_CLKSEL` (`0x1A10_40C8`). Trên FPGA (`PULP_FPGA_EMUL`), FLL được thay bằng `fpga_clk_gen`.

### 7.2 CDC và RDC

| Crossing | Cơ chế | Nguồn |
|---|---|---|
| Cluster ↔ SoC AXI | `axi_cdc_src`/`axi_cdc_dst`, gray-code FIFO `LOG_DEPTH=3` (8 entry) | `pulp_soc.sv`, `pulp_cluster.sv` |
| SoC events → Cluster | `cdc_fifo_gray_src/dst`, `EVENT_WIDTH=8` | như trên |
| Cluster → SoC DMA event/IRQ | `edge_propagator_tx/rx` | như trên |
| `ref_clk` → `soc_clk` | `pulp_sync_wedge` | `soc_peripherals.sv` |
| JTAG → SoC | `dmi_jtag` (CDC nội bộ), sync trong `apb_soc_ctrl` (`r_jtag_regi_sync`) | |
| uDMA `per_clk` ↔ `soc_clk` | Async FIFO trong từng uDMA peripheral | HDS_03 |

**RDC (Reset Domain Crossing):** `cluster_rstn` có thể assert trong khi SoC vẫn chạy. Hai nửa của `axi_cdc` nằm ở hai reset domain khác nhau, nên reset cluster giữa chừng một giao dịch AXI có thể làm lệch con trỏ FIFO **[TBD: cần phân tích RDC và quy định trình tự phần mềm: chờ hết outstanding transaction trước khi reset cluster]**.

### 7.3 Reset domains và trình tự
1. `pad_reset_n` → `safe_domain.rst_ni` → `rstgen` (đồng bộ theo `ref_clk`) → `rstn_por`.
2. `soc_clk_rst_gen`: `i_soc_rstgen` → `soc_rstn`; `i_cluster_rstgen` → `cluster_rstn` (đồng bộ theo clock tương ứng).
3. Cluster có thêm reset riêng (`rstgen_i` trong `pulp_cluster`) và chịu điều khiển của FC qua `cluster_rstn` / `cluster_pow_o`.

Reset là active-low, assert bất đồng bộ, deassert đồng bộ (theo `rstgen`).

### 7.4 Power intent
Thiết kế RTL không có UPF (Unified Power Format). Kiến trúc chuẩn bị cho 3 power domain (safe / soc / cluster): có tín hiệu `cluster_pow_o`, `cluster_byp_o`, và define `LEVEL_SHIFTER` (ASIC). Power intent: **[TBD]**.

| Power domain | Chứa | Có thể tắt | Isolation / retention |
|---|---|---|---|
| PD_SAFE | `safe_domain`, pad | Không | — |
| PD_SOC | `soc_domain` | **[TBD]** | **[TBD]** |
| PD_CLUSTER | `cluster_domain` | Có (`cluster_pow_o`) | **[TBD]**: không có isolation cell trong RTL |

## 8. Parameters và elaboration configurations

| Parameter | Mặc định | Ý nghĩa |
|---|---|---|
| `CORE_TYPE_FC` | 0 | 0 = CV32E40P; 1 = Ibex RV32IMC; 2 = Ibex RV32EC |
| `CORE_TYPE_CL` | 0 | Như trên, cho cluster |
| `USE_FPU` | 1 | FPU cho FC |
| `USE_HWPE` / `USE_HWPE_CL` | 1 / 1 | HWPE tại FC / cluster |
| `NB_CORES` | 8 | Số core cluster |
| `NB_L2_CHANNELS` | 4 | Số bank L2 interleaved |
| `AXI_ADDR_WIDTH` | 32 | |
| `AXI_CLUSTER_SOC_DATA_WIDTH` | 64 | |
| `AXI_SOC_CLUSTER_DATA_WIDTH` | 32 | |
| `AXI_USER_WIDTH` | 6 | |
| `DMI_JTAG_IDCODE` | `0x249511C3` | |
| Define `PULP_FPGA_EMUL` | off | Chế độ FPGA: thay FLL, pad, ROM |

Ràng buộc elaboration: `NB_CORES` phải là lũy thừa của 2 và ≤ 8 do event unit và core demux dùng field 3 bit **[TBD: xác nhận với ≥ 16 core]**.

## 9. Data representation và arithmetic
Không áp dụng ở cấp hệ thống. Toàn hệ thống dùng little-endian, word 32-bit, địa chỉ byte. Số thực trong FC dùng Zfinx (thanh ghi integer), trong cluster dùng FPU chia sẻ (fpnew).

## 10. Detailed functional behavior

### 10.1 Modes và state transitions: boot flow

1. Sau reset, `fc_fetch_en_i = 1` (gán cứng trong `pulp.sv`), nên FC bắt đầu fetch ngay.
2. Boot address mặc định là `0x1A00_0080` (`apb_soc_ctrl.r_bootaddr`). Đây là Boot ROM; RI5CY cộng offset `0x80`.
3. Boot ROM đọc `pad_bootsel[1:0]` (`REG_BOOTSEL` `0x1A10_40C4`) để chọn nguồn boot: JTAG, SPI flash, HyperFlash… **[TBD: mapping cụ thể nằm trong firmware ROM]**.
4. FC bật cluster: cấu hình FLL cluster → ghi `CLUSTER_CTRL` (`0x1A10_4070`: bit0 `byp`, bit1 `pow`, bit3 `rstn`) → ghi `BOOT_ADDR[i]` và `FETCH_EN` của `cluster_control_unit` (`0x1020_0040`, `0x1020_0008`). Bit `fetch_en` (bit2) và `CLUSTER_BOOT_ADDR0/1` của SoC **không được nối** vào cluster (`cluster_domain.sv:287–289`); xem [HDS_08](HDS_08_cluster_control_unit.md). Cluster boot tại `BOOT_ADDR = 0x1C00_0000` (L2).

| Trạng thái hệ thống | Điều kiện | Clock |
|---|---|---|
| RESET | `pad_reset_n = 0` | Chỉ `ref_clk` |
| FC_RUN | Sau reset, cluster tắt | `soc_clk`, `per_clk` |
| CLUSTER_RUN | FC đã bật cluster | Thêm `cluster_clk` |
| CLUSTER_SLEEP | Mọi cluster core chờ event (EU gate clock) | `cluster_clk` bị gate từng core |
| DEBUG_HALT | Debugger halt FC hoặc cluster core | Không đổi |

### 10.2 Operations
Các operation cấp hệ thống: boot (§10.1), DMA L2 ↔ TCDM (HDS_06), DMA I/O ↔ L2 (HDS_03), đồng bộ core bằng barrier/mutex (HDS_07), debug (HDS_05).

### 10.3 Cycle-level behavior
Chi tiết cycle-level nằm trong HDS. Ở cấp hệ thống: truy cập L2 qua TCDM có `gnt` cùng chu kỳ và `r_valid` chu kỳ kế tiếp nếu không xung đột bank; truy cập qua AXI CDC thêm latency đồng bộ của gray FIFO (vài chu kỳ của mỗi clock) **[TBD: số chu kỳ đo trên mô phỏng]**.

### 10.4 Arbitration, buffering và throughput
- `interleaved_crossbar` và `contiguous_crossbar`: arbitration round-robin theo từng bank (`tcdm_interconnect`).
- `axi_xbar`: round-robin, tối đa outstanding theo cấu hình `axi_xbar` trong `soc_interconnect`.
- AXI CDC: buffer 8 entry mỗi kênh.
- Throughput tóm tắt ở §13.

### 10.5 Memories và storage

| Memory | Kích thước | Tổ chức | Clock |
|---|---|---|---|
| L2 interleaved | 512 KiB | 4 bank × 32-bit, interleaved theo word | `soc_clk` |
| L2 private | 2 × 32 KiB | 2 bank liên tục | `soc_clk` |
| Boot ROM | 32 KiB | 8K × 32-bit | `soc_clk` |
| TCDM | 64 KiB | 16 bank × 4 KiB, interleaved theo word | `cluster_clk` |
| I-cache | 4 KiB L1.5 shared + L1 private | 4-way | `cluster_clk` |

## 11. Register và programming model

### 11.1 Memory map (CSR specification source)

![Memory map hệ thống](diagrams/has_memory_map.svg)

| Vùng | Start | End (exclusive) | Size | Slave | Nguồn |
|---|---|---|---|---|---|
| Cluster alias | `0x0000_0000` | `0x0040_0000` | 4 MiB | Cluster hiện hành (chỉ thấy từ cluster core) | `CLUSTER_ALIAS`, `core_demux.sv` |
| Cluster (AXI plug) | `0x1000_0000` | `0x1040_0000` | 4 MiB | `pulp_cluster` qua AXI S2C | `SOC_MEM_MAP_AXI_PLUG_*` |
| ↳ TCDM L1 | `0x1000_0000` | `0x1001_0000` | 64 KiB | `tcdm_banks_wrap` | `cluster_bus_defines.sv` |
| ↳ Cluster peripherals | `0x1020_0000` | `0x1020_4000` | 16 × 1 KiB | `cluster_peripherals` | `xbar_pe_wrap.sv` |
| Boot ROM | `0x1A00_0000` | `0x1A04_0000` | 256 KiB window, 32 KiB thực | `boot_rom` | `SOC_MEM_MAP_BOOT_ROM_*` |
| SoC peripherals (APB) | `0x1A10_0000` | `0x1A40_0000` | 3 MiB window | `periph_bus_wrap` | `SOC_MEM_MAP_PERIPHERALS_*` |
| L2 private bank 0 | `0x1C00_0000` | `0x1C00_8000` | 32 KiB | `l2_ram_multi_bank` | `soc_mem_map.svh` |
| L2 private bank 1 | `0x1C00_8000` | `0x1C01_0000` | 32 KiB | `l2_ram_multi_bank` | `soc_mem_map.svh` |
| L2 interleaved | `0x1C01_0000` | `0x1C09_0000` | 512 KiB | 4 bank interleaved | `soc_mem_map.svh` |

Chi tiết APB peripheral map xem HDS_03 §4. Chi tiết cluster peripheral xem HDS_04 §6. Register của từng block nằm trong HDS tương ứng.

**Lưu ý (FC alias):** Trong `soc_interconnect_wrap.sv`, data port của FC được remap: khi `addr[31:20] == 12'h000` thì thay bằng `12'h1C0`. Nhờ vậy FC thấy vùng `0x0000_0000–0x000F_FFFF` như alias của `0x1C00_0000–0x1C0F_FFFF` (L2 private + phần đầu L2 interleaved). Instruction port của FC không được remap.

### 11.2 Software sequences
Trình tự bật cluster (FC chạy):

```c
// 1. Cấu hình FLL cluster (apb_fll_if, 0x1A10_0000) – giá trị phụ thuộc tần số mục tiêu
// 2. Cấp nguồn, bỏ bypass, nhả reset cluster
*(volatile uint32_t*)0x1A104070 = (1u << 1) | (1u << 3);   // CLUSTER_CTRL: pow=1, rstn=1
// 3. Đặt boot address và bật fetch cho 8 core (cluster_control_unit)
for (int i = 0; i < 8; i++)
    *(volatile uint32_t*)(0x10200040 + 4 * i) = 0x1C000000; // BOOT_ADDR[i]
*(volatile uint32_t*)0x10200008 = 0xFF;                      // FETCH_EN
```

Các trình tự khác: DMA (HDS_06 §5.4), event/barrier (HDS_07 §7), uDMA (HDS_03).

### 11.3 Kết nối CSR với design
Mỗi block giữ register riêng, giải mã trong block; không có register file tập trung. `apb_soc_ctrl` (`0x1A10_4000`) là nơi tập trung các tín hiệu điều khiển cấp chip: pad cfg (thanh ghi `PADFUN` tồn tại nhưng không có tác dụng, HDS_01 L1), boot address, cluster control, `CLKSEL`, `JTAGREG`.

### 11.4 Hành vi truy cập APB
- Mọi register APB là 32-bit; truy cập byte/halfword ra APB **[TBD: hành vi của `axi_lite_to_apb` với `wstrb` không đủ]**.
- Một số slave không trả `PSLVERR` (gán `0`), xem §12.

## 12. Error handling và recovery

| Nguồn lỗi | Hành vi | Nguồn RTL |
|---|---|---|
| Địa chỉ TCDM không thuộc vùng nào | `tcdm_error_slave` trả response lỗi (`r_opc`) cho master | `soc_interconnect.sv` |
| Lỗi trên đường AXI → APB | `PSLVERR` chuyển thành AXI `SLVERR` bởi `axi_lite_to_apb` | `soc_interconnect_wrap.sv` |
| Slave không báo lỗi | `soc_event_generator`, stdout: `PSLVERR = 0` | `soc_event_generator.sv:425`, `soc_peripherals.sv:293` |
| stdout slave khi synthesis | `pready = 0`, treo bus nếu bị truy cập | HDS_03 |
| AXI error ở MCHAN | Bị bỏ qua, transfer vẫn báo hoàn tất | HDS_06 L5 |
| Exception trong core | Bus error → exception/trap theo core (CV32E40P) | core |

Không có cơ chế recovery bằng phần cứng (không có watchdog, không có timeout bus). Recovery dựa vào reset hoặc debugger **[TBD: có cần watchdog không]**.

## 13. Performance, power và area (PPA)

| Chỉ số | Giá trị lý thuyết (trên mỗi chu kỳ clock tương ứng) | Căn cứ |
|---|---|---|
| Băng thông L2 interleaved | 4 bank × 4 B = 16 B/chu kỳ `soc_clk` | `NB_L2_CHANNELS = 4` |
| Băng thông TCDM | 16 bank × 4 B = 64 B/chu kỳ `cluster_clk` | 16 bank |
| Băng thông C2S AXI | 8 B/chu kỳ (64-bit), bị giới hạn bởi 4 port TCDM 32-bit phía SoC | `axi64_2_lint32_wrap` |
| Băng thông S2C AXI | 4 B/chu kỳ (32-bit) | `AXI_SOC_CLUSTER_DATA_WIDTH` |
| MCHAN | 8 outstanding burst, burst tối đa 256 B | HDS_06 |
| Tần số FPGA | 20 MHz SoC / cluster, 10 MHz PER | §1.2 D2 |
| Tần số ASIC, công suất, diện tích | **[TBD]**: không có dữ liệu trong repo | — |

## 14. RTL implementation contract

### 14.1 Coding baseline
- SystemVerilog IEEE 1800-2012; quản lý dependency bằng Bender (`Bender.yml`, `Bender.lock`) hoặc IPApproX (`ips_list.yml`).
- Flip-flop dùng reset bất đồng bộ active-low (`rst_ni`); clock gating và clock mux dùng cell trong `tech_cells_generic` (`pulp_clock_gating`, `pulp_clock_mux2`) để thay bằng cell công nghệ.
- Không có latch chủ ý, trừ clock gating cell **[TBD: chạy lint xác nhận]**.

### 14.2 RTL hierarchy

```text
pulp                              rtl/pulp/pulp.sv
├── pad_frame                     rtl/pulp/pad_frame.sv
├── safe_domain                   rtl/pulp/safe_domain.sv
│   ├── pad_control               rtl/pulp/pad_control.sv
│   └── rstgen                    (common_cells / tech_cells)
├── soc_domain                    rtl/pulp/soc_domain.sv
│   └── pulp_soc                  pulp_soc/rtl/pulp_soc/pulp_soc.sv
│       ├── fc_subsystem          (riscv_core | ibex_core, apb_interrupt_cntrl, fc_hwpe)
│       ├── soc_interconnect_wrap (axi64_2_lint32, soc_interconnect, axi_lite_to_apb)
│       ├── l2_ram_multi_bank, boot_rom
│       ├── soc_peripherals       (periph_bus_wrap, apb_fll_if, apb_gpio, udma_subsystem,
│       │                          apb_soc_ctrl, apb_adv_timer, soc_event_generator,
│       │                          apb_timer_unit, apb_dummy_registers)
│       ├── soc_clk_rst_gen       (3× FLL, clock mux, rstgen)
│       ├── dmi_jtag, dm_top, jtag_tap_top (rtl/pulp), lint_jtag_wrap, apb2per
│       └── axi_cdc_src / axi_cdc_dst / cdc_fifo_gray_src
└── cluster_domain                rtl/pulp/cluster_domain.sv
    └── pulp_cluster              pulp_cluster/rtl/pulp_cluster.sv
        ├── core_region ×8, shared_fpu_cluster, icache_hier_top
        ├── cluster_interconnect_wrap (HCI), tcdm_banks_wrap
        ├── dmac_wrap (MCHAN), hwpe_subsystem
        ├── cluster_peripherals, xbar_pe_wrap, cluster_bus_wrap
        └── axi2mem / axi2per / per2axi, axi_cdc_src/dst
```

### 14.3 Synthesis assumptions
- SRAM (L2, TCDM, ROM) được thay bằng memory macro qua wrapper `tc_sram` / `generic_memory` **[TBD: tên macro theo công nghệ]**.
- FLL là hard macro (`gf22_FLL`), không tổng hợp được; khi `PULP_FPGA_EMUL` thì thay bằng Xilinx clock manager.
- Pad cell (`pad_functional_pd/pu`) là cell thư viện I/O.
- Cluster và SoC tổng hợp riêng được, nối bằng biên AXI CDC.

## 15. Verification specification

### 15.1 Scope và strategy
- Testbench: `rtl/tb/tb_pulp.sv`, kèm JTAG VIP (`jtag_pkg`, `SimJTAG`, `SimDTM`), UART VIP, SPI flash VIP, HyperRAM/HyperFlash, camera, I2S, I2C EEPROM (`rtl/vip`).
- Regression: `tests/` (`update-regression-tests`), dùng PULP-SDK.
- Chiến lược: test phần mềm chạy trên core (directed), cộng VIP cho I/O; verification cấp block nằm trong HDS.

### 15.2 Requirement-based test plan

| Test | Requirement | Mô tả | Phương pháp |
|---|---|---|---|
| V-SYS-01 | REQ-SYS-01 | Boot hello world, kiểm tra PC đầu tiên | Simulation, waveform |
| V-SYS-02 | REQ-SYS-02 | Truy cập mọi vùng §11.1 và địa chỉ ngoài vùng | Directed + assertion |
| V-SYS-03 | REQ-SYS-03 | Mỗi master ghi/đọc L2 private và interleaved | Directed |
| V-SYS-04 | REQ-SYS-04 | Bật cluster, 8 core chạy và báo EOC | Directed (PULP-SDK) |
| V-SYS-05 | REQ-SYS-05 | Quét tỉ lệ `soc_clk`/`cluster_clk`, chạy DMA | Simulation + CDC sign-off |
| V-SYS-06 | REQ-SYS-06 | uDMA, timer, GPIO sinh event, kiểm tra IRQ FC và event cluster | Directed |
| V-SYS-07 | REQ-SYS-07 | Debug qua JTAG VIP: halt, đọc/ghi, resume | Simulation (SimJTAG) |
| V-SYS-08 | REQ-SYS-08 | Chọn bypass FLL qua PULP TAP, đọc lại `REG_CLKSEL` | Directed |
| V-SYS-09 | REQ-SYS-09 | DMA double buffering song song với tính toán | Directed |
| V-SYS-10 | REQ-SYS-10 | Assert reset giữa lúc chạy, kiểm tra khởi động lại | Simulation + RDC sign-off |

### 15.3 Assertions và coverage
Đề xuất: assertion giao thức AXI/APB tại biên SoC ↔ cluster và APB node; coverage cho mọi vùng memory map, mọi IRQ/event line, mọi boot mode. Hiện repo chưa có SVA cấp hệ thống **[TBD]**.

### 15.4 Formal, CDC và RDC
- CDC: mọi crossing ở §7.2 phải được tool CDC công nhận (gray FIFO, synchronizer 2-FF).
- RDC: phân tích `cluster_rstn` so với `soc_rstn` (§7.2).
- Formal: address decoder của `soc_interconnect` và `xbar_pe_wrap`.

## 16. DFT và testability

| Hạng mục | Hiện trạng | Nguồn |
|---|---|---|
| `test_mode`, `dft_cg_enable` | Sinh trong `safe_domain` và được gán cố định `0`; được nối tới `soc_domain` | `pulp.sv:299–300, 746–748, 1009–1010` |
| `test_mode` cluster | Gán cứng `1'b0` | `cluster_domain.sv:288` |
| Scan chain | Không có trong RTL (chèn khi synthesis) **[TBD]** | — |
| JTAG scan | PULP TAP có chain `confreg` và memory chain cho debug, không phải boundary scan | `jtag_tap_top.sv` |
| MBIST | Không có **[TBD]** | — |
| Clock gating khi test | `dft_cg_enable` nối tới clock gating cell để ép clock bật | `tech_cells_generic` |

## 17. Physical design và timing integration

### 17.1 Timing constraints và budgets
Repo chỉ có constraint FPGA (`fpga/pulp-vcu118/constraints/vcu118.xdc`, `fpga/pulp-zcu102/constraints/zcu102.xdc`). Nội dung chính, dùng làm cơ sở cho SDC ASIC:

| Ràng buộc | Giá trị (VCU118) |
|---|---|
| `ref_clk` board | 8 ns (125 MHz, vào clock manager) |
| `tck` (JTAG) | 100 ns (10 MHz) |
| JTAG I/O | `set_max_delay 20 ns` cho `tdo/tms/tdi` |
| CDC trong `dmi_jtag` | `set_max_delay -datapath_only 20 ns` |
| Nhóm clock bất đồng bộ | `slow_clk`, `soc_clk`, `cluster_clk`; `per_clk` với `soc_clk`; `tck` với `soc_clk` |
| `pad_reset` | `set_false_path` |
| HyperBus | Generated clock ×2 / ÷2 từ `per_clk`; CDC FIFO `set_max_delay -datapath_only 30 ns` |

Quy tắc cho SDC ASIC (đề xuất): khai báo mỗi output FLL là một clock riêng; đặt các domain ở §7.1 vào clock group bất đồng bộ; với gray FIFO dùng `set_max_delay -datapath_only` bằng một chu kỳ của clock nhanh hơn thay cho `set_false_path`.

### 17.2 Physical assumptions
- Ba vùng power (§7.4) nên tách thành ba partition: safe, SoC, cluster.
- Biên SoC ↔ cluster chỉ gồm AXI CDC và event CDC, nên cluster có thể làm hard macro riêng.
- Floorplan, pad ring, công nghệ: **[TBD]**.

## 18. Security, safety và reliability

| Hạng mục | Hiện trạng | Nguồn |
|---|---|---|
| Privilege mode | FC: `PULP_SECURE = 1` (có U-mode và PMP của CV32E40P); cluster: `PULP_SECURE = 0` (chỉ M-mode) | `fc_subsystem.sv:124`, `core_region.sv:220` |
| Bảo vệ bus | Không có firewall; mọi master truy cập được toàn bộ address map | §5.3 |
| Debug | JTAG luôn mở, không có cơ chế khóa debug **[TBD]** | HDS_05 |
| ECC / parity bộ nhớ | Không có trong L2, TCDM, ROM | `pulp_soc.sv` |
| Watchdog | Không có | — |
| Safety (ISO 26262…) | Không nhắm tới | — |

## 19. Requirement-to-verification traceability

| Requirement | Test | Trạng thái |
|---|---|---|
| REQ-SYS-01 | V-SYS-01 | Có test trong regression PULP-SDK **[TBD: tên test]** |
| REQ-SYS-02 | V-SYS-02 | Chưa có test cho vùng ngoài map |
| REQ-SYS-03 | V-SYS-03 | **[TBD]** |
| REQ-SYS-04 | V-SYS-04 | Có (test cluster trong PULP-SDK) **[TBD: tên test]** |
| REQ-SYS-05 | V-SYS-05 | Chưa có quét tỉ lệ clock |
| REQ-SYS-06 | V-SYS-06 | **[TBD]** |
| REQ-SYS-07 | V-SYS-07 | Có (testbench hỗ trợ boot qua JTAG) |
| REQ-SYS-08 | V-SYS-08 | **[TBD]** |
| REQ-SYS-09 | V-SYS-09 | **[TBD]** |
| REQ-SYS-10 | V-SYS-10 | Chưa có |

## 20. Assumptions, dependencies và decisions

| ID | Loại | Nội dung |
|---|---|---|
| A1 | Assumption | IP version lấy theo `Bender.yml`/`Bender.lock` tại commit đã ghi |
| A2 | Assumption | FPGA `ref_clk` = 32,768 kHz (từ `SLOW_CLK_PERIOD_NS`); ASIC giả định tương tự |
| DEC1 | Decision | Giữ cluster và SoC bất đồng bộ (AXI CDC) để scale tần số độc lập |
| DEC2 | Decision | Số mục trong HAS theo đúng template VLSIT; nội dung chi tiết nằm trong HDS |
| O1 | Open | Tần số `ref_clk` ASIC phụ thuộc board/ASIC: **[TBD]** |
| O2 | Open | Mapping `bootsel` → boot mode nằm trong boot ROM firmware: **[TBD]** |
| O3 | Open | Power intent (UPF) chưa có trong repo |
| O4 | Open | `dma_pe_irq_valid_i` và `pf_evt_valid_i` đang gán `'0` trong `pulp.sv`, tức chưa sử dụng |
| O5 | Open | Tín hiệu `cluster_fetch_enable` / `cluster_boot_addr` từ SoC không được nối vào cluster (HDS_08 L1) |
| O6 | Open | Chưa có SDC cho ASIC, chưa có dữ liệu PPA |
| O7 | Open | Phân tích RDC khi reset cluster lúc đang có giao dịch AXI (§7.2) |

## 21. Glossary

| Từ | Giải thích |
|---|---|
| FC | Fabric Controller: lõi RISC-V điều khiển SoC |
| TCDM | Tightly-Coupled Data Memory: L1 chia sẻ trong cluster |
| LINT / HCI | Logarithmic Interconnect / Heterogeneous Cluster Interconnect |
| uDMA | micro-DMA: DMA tự động cho I/O peripheral |
| HWPE | Hardware Processing Engine: accelerator |
| FLL | Frequency-Locked Loop |
| DTM / DM | Debug Transport Module / Debug Module (RISC-V debug) |
| SBA | System Bus Access |
| EU | Event Unit |
| C2S / S2C | Cluster-to-SoC / SoC-to-Cluster |
| CDC / RDC | Clock Domain Crossing / Reset Domain Crossing |
| DFT / MBIST | Design for Testability / Memory Built-In Self-Test |
| PMP | Physical Memory Protection (RISC-V) |
| PPA | Performance, Power, Area |
| SDC / XDC | Synopsys Design Constraints / Xilinx Design Constraints |
| UPF | Unified Power Format |

## 22. References dùng để định hình tài liệu
- VLSIT RTL Generator AI Flow, `spec_template/VLSIT_ASIC_IP_Design_Specification_Template.md` (commit `ffe1dfc`).
- Các tài liệu chuẩn ở §2.1.
