# PULP — Hardware Specifications

Bộ tài liệu này được sinh từ việc phân tích source RTL của `pulp` và các IP phụ thuộc (`pulp_soc` v3.0.1, `pulp_cluster` @ `db2e173`, …). Cấu trúc tài liệu theo template của VLSIT (`VLSIT_ASIC_IP_Design_Specification_Template.md`).

| Tài liệu | Nội dung |
|---|---|
| [HAS_pulp.md](HAS_pulp.md) | Hardware Architecture Specification: toàn hệ thống |
| [HDS_01_top_safe_domain.md](HDS_01_top_safe_domain.md) | Top-level, pad frame, safe domain |
| [HDS_02_soc_domain.md](HDS_02_soc_domain.md) | `pulp_soc`: FC, interconnect, L2, ROM, clock/reset |
| [HDS_03_soc_peripherals.md](HDS_03_soc_peripherals.md) | APB peripheral, uDMA, SoC control, timer, event |
| [HDS_04_cluster.md](HDS_04_cluster.md) | `pulp_cluster` 8 core |
| [HDS_05_debug.md](HDS_05_debug.md) | JTAG, RISC-V Debug Module |
| [HDS_06_mchan.md](HDS_06_mchan.md) | Cluster DMA (MCHAN) |
| [HDS_07_event_unit.md](HDS_07_event_unit.md) | Cluster Event Unit (`event_unit_flex`) |
| [HDS_08_cluster_control_unit.md](HDS_08_cluster_control_unit.md) | Cluster Control Unit |

## Sơ đồ
Thư mục `diagrams/` chứa mỗi sơ đồ ở hai dạng:
- `.drawio`: mở và sửa bằng draw.io / diagrams.net;
- `.svg`: nhúng vào Markdown.

Cả hai đều được sinh từ `diagrams/gen_diagrams.py`:

```bash
python3 doc/spec/diagrams/gen_diagrams.py
```

Nếu sửa trực tiếp file `.drawio`, cần xuất lại `.svg` bằng draw.io, vì chạy lại script sẽ ghi đè các thay đổi đó.

## Quy ước
- **[TBD]**: thông tin chưa xác nhận được từ source; cần review.
- Tham chiếu `file:line` dựa trên commit ghi ở trang đầu mỗi tài liệu.

## Bản DOCX

- `docx/*.docx`: bản Word của HAS và HDS_01…08 (A4, Arial, đen trắng, có mục lục và đánh số hình).
  Khi mở lần đầu, Word sẽ hỏi cập nhật field: chọn **Yes** để điền mục lục.
- Tạo lại:
  1. `python3 diagrams/gen_diagrams.py` — sinh `.drawio` + `.svg`.
  2. `node diagrams/check_render.js` — kiểm tra layout (box chồng lấn, chữ tràn box, đường nối cắt box, nhãn chồng lấn) và xuất `.png` độ phân giải 3×.
  3. `node md2docx.js` — chuyển Markdown → `docx/`.
