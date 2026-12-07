# PULP — Hardware Architecture Specification (HAS)

| Mục | Giá trị |
|---|---|
| Tài liệu | HAS_pulp |
| Phiên bản | 0.1 (draft, sinh từ phân tích source) |
| Ngày | 2026-12-05 |
| Phạm vi source | `pulp` @ `b6ae547`, `pulp_soc` v3.0.1, `pulp_cluster` @ `db2e173` |
| Template tham chiếu | VLSIT `VLSIT_ASIC_IP_Design_Specification_Template.md`, `VLSIT_Commercial_HDS_Section_Guide.md` |
| Trạng thái | Draft — cần review của kỹ sư thiết kế |

> **Quy ước:** Tài liệu viết bằng tiếng Việt và giữ nguyên thuật ngữ kỹ thuật tiếng Anh. Mỗi thông tin đều có tham chiếu tới file source (`file:line` hoặc tên module). Những mục chưa xác nhận được từ source được đánh dấu **[TBD]** (To Be Determined: chưa xác định).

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
| [diagrams/](diagrams/) | Sơ đồ `.drawio` (sửa được) và `.svg` (hiển thị) |

---

## 1. Mục đích, phạm vi và bối cảnh

### 1.1 Mục đích
Tài liệu mô tả kiến trúc phần cứng của **PULP** (Parallel Ultra-Low-Power platform). Đây là SoC (System-on-Chip) gồm:
- một **Fabric Controller (FC)**: lõi RISC-V đơn, điều khiển hệ thống và I/O;
- một **cluster** 8 lõi RISC-V, chia sẻ bộ nhớ L1 (TCDM: Tightly-Coupled Data Memory), dùng để tăng tốc tính toán song song.

Đối tượng đọc: kỹ sư kiến trúc, RTL design, DV (Design Verification), firmware và PD (Physical Design).

### 1.2 Phạm vi
- **Trong phạm vi:** cấu trúc phân cấp, các domain, memory map, bus, clock/reset, interrupt/event, boot, debug.
- **Ngoài phạm vi:** chi tiết micro-architecture của core RISC-V (CV32E40P/Ibex), FPU (fpnew), và các IP lá (`common_cells`, `axi`). Các IP này chỉ được tham chiếu.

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

### 1.4 Ứng dụng
Edge AI/ML inference, xử lý tín hiệu (audio, image) năng lượng thấp, sensor hub. Cluster đa lõi chạy các kernel song song; FC xử lý I/O và điều khiển, có thể power-gate cluster khi không dùng (`cluster_pow_o`).

## 2. Normative references

| Ref | Tài liệu | Áp dụng |
|---|---|---|
| R1 | AMBA AXI4 (ARM IHI 0022) | SoC ↔ Cluster, cluster bus |
| R2 | AMBA APB (ARM IHI 0024) | SoC peripheral bus |
| R3 | RISC-V Unprivileged / Privileged ISA | FC và cluster core |
| R4 | RISC-V External Debug Support 0.13.2 | Debug Module |
| R5 | IEEE 1149.1 (JTAG) | Debug transport |
| R6 | PULP README / source code | Source of truth |

**Source of truth:** Khi tài liệu và RTL không khớp nhau, RTL tại commit ghi trên trang đầu được ưu tiên.

## 3. Kiến trúc tổng thể

### 3.1 Block diagram

![Sơ đồ khối top-level PULP](diagrams/has_pulp_top.svg)

*Nguồn: [diagrams/has_pulp_top.drawio](diagrams/has_pulp_top.drawio)*

### 3.2 Phân cấp (hierarchy)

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

### 3.3 Vai trò các domain

| Domain | Vai trò | Clock | Reset | HDS |
|---|---|---|---|---|
| Pad ring | Chuyển đổi tín hiệu chip ↔ core, pull, OEN | — | — | HDS_01 |
| `safe_domain` | Always-on: pad mux/cfg, reset synchronizer, slow clock | `ref_clk` | `pad_reset_n` | HDS_01 |
| `soc_domain` | FC, L2, interconnect, peripheral, sinh clock | `soc_clk`, `per_clk` | `soc_rstn` | HDS_02, HDS_03 |
| `cluster_domain` | Tính toán song song 8 core | `cluster_clk` | `cluster_rstn` | HDS_04 |

## 4. Memory map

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

Chi tiết APB peripheral map xem HDS_03 §4. Chi tiết cluster peripheral xem HDS_04 §6.

**Lưu ý (FC alias):** Trong `soc_interconnect_wrap.sv`, data port của FC được remap: khi `addr[31:20] == 12'h000` thì thay bằng `12'h1C0`. Nhờ vậy FC thấy vùng `0x0000_0000–0x000F_FFFF` như alias của `0x1C00_0000–0x1C0F_FFFF` (L2 private + phần đầu L2 interleaved). Instruction port của FC không được remap.

## 5. Interconnect architecture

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
3. **AXI path (`lint2axi` → `axi_xbar_intf`):** cluster (`0x1000_0000`) và peripheral (`0x1A10_0000`). Peripheral đi tiếp qua AXI → AXI-Lite → APB.

Địa chỉ không khớp luật nào được trả lỗi bởi `tcdm_error_slave`.

## 6. Clock, reset và power

![Cấu trúc clock và reset](diagrams/has_clock_reset.svg)

### 6.1 Clock domains

| Clock | Nguồn | Dùng cho |
|---|---|---|
| `ref_clk` | `pad_xtal_in` (32 kHz RTC theo README **[TBD]**) | `safe_domain`, FLL reference, timer |
| `slow_clk` | = `ref_clk` (ASIC); `fpga_slow_clk_gen` (FPGA) | Timer, RTC |
| `soc_clk` | FLL SoC hoặc bypass `ref_clk` | FC, L2, interconnect, APB |
| `per_clk` | FLL PER | Tầng giao tiếp ngoại vi của uDMA |
| `cluster_clk` | FLL CLUSTER (sinh trong SoC, gửi sang cluster) | `pulp_cluster` |
| `jtag_tck` | Pad | DTM, PULP TAP |

Bypass: `sel_fll_clk` (`pulp_clock_mux2`) chọn `ref_clk` thay cho output FLL. Tín hiệu này do PULP JTAG TAP (`sel_fll_clk_o`) điều khiển, và đọc lại được qua `REG_CLKSEL` (`0x1A10_40C8`). Trên FPGA (`PULP_FPGA_EMUL`), FLL được thay bằng `fpga_clk_gen`.

### 6.2 CDC
| Crossing | Cơ chế | Nguồn |
|---|---|---|
| Cluster ↔ SoC AXI | `axi_cdc_src`/`axi_cdc_dst`, gray-code FIFO `LOG_DEPTH=3` (8 entry) | `pulp_soc.sv`, `pulp_cluster.sv` |
| SoC events → Cluster | `cdc_fifo_gray_src/dst`, `EVENT_WIDTH=8` | như trên |
| Cluster → SoC DMA event/IRQ | `edge_propagator_tx/rx` | như trên |
| `ref_clk` → `soc_clk` | `pulp_sync_wedge` | `soc_peripherals.sv` |
| JTAG → SoC | `dmi_jtag` (CDC nội bộ), sync trong `apb_soc_ctrl` (`r_jtag_regi_sync`) | |

### 6.3 Reset
1. `pad_reset_n` → `safe_domain.rst_ni` → `rstgen` (đồng bộ theo `ref_clk`) → `rstn_por`.
2. `soc_clk_rst_gen`: `i_soc_rstgen` → `soc_rstn`; `i_cluster_rstgen` → `cluster_rstn` (đồng bộ theo clock tương ứng).
3. Cluster có thêm reset riêng (`rstgen_i` trong `pulp_cluster`) và chịu điều khiển của FC qua `cluster_rstn` / `cluster_pow_o`.

Reset là active-low, assert bất đồng bộ, deassert đồng bộ (theo `rstgen`).

### 6.4 Power
Thiết kế RTL không có UPF (Unified Power Format). Kiến trúc chuẩn bị cho 3 power domain (safe / soc / cluster): có tín hiệu `cluster_pow_o`, `cluster_byp_o`, và define `LEVEL_SHIFTER` (ASIC). Power intent: **[TBD]**.

## 7. Interrupt và event

- **FC:** `apb_interrupt_cntrl` (FC EU, `0x1A10_9000`) gom IRQ từ timer, GPIO, `soc_event_generator`, cluster (`cluster_irq`).
- **SoC event:** `soc_event_generator` nhận event từ uDMA, timer, GPIO và SW event. Event được đẩy tới FC và tới cluster (qua async FIFO 8-bit).
- **Cluster:** `event_unit_flex` gom 32 event mỗi core (`cluster_event_map.sv`): `[7:0]` SW, `[9:8]` DMA, `[11:10]` timer, `[15:12]` accelerator, `16` barrier, `17` mutex, `18` dispatch, `[23:22]` cluster (SoC) event, `27` periph FIFO.

## 8. Boot flow

1. Sau reset, `fc_fetch_en_i = 1` (gán cứng trong `pulp.sv`), nên FC bắt đầu fetch ngay.
2. Boot address mặc định là `0x1A00_0080` (`apb_soc_ctrl.r_bootaddr`). Đây là Boot ROM; RI5CY cộng offset `0x80`.
3. Boot ROM đọc `pad_bootsel[1:0]` (`REG_BOOTSEL` `0x1A10_40C4`) để chọn nguồn boot: JTAG, SPI flash, HyperFlash… **[TBD: mapping cụ thể nằm trong firmware ROM]**.
4. FC bật cluster: cấu hình FLL cluster → ghi `CLUSTER_CTRL` (`0x1A10_4070`: bit0 `byp`, bit1 `pow`, bit3 `rstn`) → ghi `BOOT_ADDR[i]` và `FETCH_EN` của `cluster_control_unit` (`0x1020_0040`, `0x1020_0008`). Bit `fetch_en` (bit2) và `CLUSTER_BOOT_ADDR0/1` của SoC **không được nối** vào cluster (`cluster_domain.sv:287–289`); xem [HDS_08](HDS_08_cluster_control_unit.md). Cluster boot tại `BOOT_ADDR = 0x1C00_0000` (L2).

## 9. Parameters cấp hệ thống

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

## 10. Verification overview
- Testbench: `rtl/tb/tb_pulp.sv`, kèm JTAG VIP (`jtag_pkg`, `SimJTAG`, `SimDTM`), UART VIP, SPI flash VIP, HyperRAM/HyperFlash, camera, I2S, I2C EEPROM (`rtl/vip`).
- Regression: `tests/` (`update-regression-tests`), dùng PULP-SDK.
- Sign-off check đề xuất: CDC/RDC (Reset Domain Crossing) cho các crossing ở §6.2, lint, formal cho address decoder.

## 11. Assumptions, dependencies, open issues

| ID | Nội dung |
|---|---|
| A1 | IP version lấy theo `Bender.yml`/`Bender.lock` tại commit đã ghi |
| O1 | Clock `ref_clk` (32 kHz hay MHz) phụ thuộc board/ASIC: **[TBD]** |
| O2 | Mapping `bootsel` → boot mode nằm trong boot ROM firmware: **[TBD]** |
| O3 | Power intent (UPF) chưa có trong repo |
| O4 | `dma_pe_irq_valid_i` và `pf_evt_valid_i` đang gán `'0` trong `pulp.sv`, tức chưa sử dụng |
| O5 | Tín hiệu `cluster_fetch_enable` / `cluster_boot_addr` từ SoC không được nối vào cluster (HDS_08 L1) |

## 12. Glossary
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
