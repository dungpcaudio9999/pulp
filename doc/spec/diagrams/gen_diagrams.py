#!/usr/bin/env python3
"""Generate PULP HAS/HDS block diagrams as editable .drawio and rendered .svg.

Each diagram is described once (boxes + edges) and emitted in both formats so
the Markdown specs can embed the SVG while engineers edit the .drawio source.
Run:  python3 gen_diagrams.py   (writes next to this script)
"""
import os
from xml.sax.saxutils import escape

OUT = os.path.dirname(os.path.abspath(__file__))

# Monochrome palette (fill, stroke): professional black-and-white drawings.
# Containers get a very light grey so nested blocks stay readable in print.
_W = ("#FFFFFF", "#000000")
C = {k: _W for k in ("top", "safe", "soc", "cluster", "mem", "bus", "per", "dbg", "ext")}
CONTAINER = ("#F2F2F2", "#000000")


def _fill(b):
    return CONTAINER if b["container"] else C[b["kind"]]


class Diagram:
    def __init__(self, name, w, h):
        self.name, self.w, self.h = name, w, h
        self.boxes, self.edges = [], []

    def box(self, bid, x, y, w, h, label, kind="soc", container=False, font=12):
        self.boxes.append(dict(id=bid, x=x, y=y, w=w, h=h, label=label,
                               kind=kind, container=container, font=font))
        return bid

    def edge(self, pts, label="", both=False, dashed=False, width=1.5, lp=None):
        """pts: list of (x, y) absolute points; arrow at last point.
        lp: optional (x, y) centre of the label; default is the middle of the
        first segment."""
        self.edges.append(dict(pts=pts, label=label, both=both,
                               dashed=dashed, width=width, lp=lp))

    # ------------------------------------------------------------------ drawio
    def to_drawio(self):
        cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
        for b in self.boxes:
            fill, stroke = _fill(b)
            va = "top" if b["container"] else "middle"
            style = (f"rounded=0;whiteSpace=wrap;html=1;fontFamily=Arial;fontColor=#000000;fillColor={fill};"
                     f"strokeColor={stroke};verticalAlign={va};fontStyle={1 if b['container'] else 0};"
                     f"fontSize={b['font']};strokeWidth=1.5;")
            lbl = escape(b["label"].replace("\n", "<br>"), {'"': "&quot;"})
            cells.append(
                f'<mxCell id="{b["id"]}" value="{lbl}" style="{style}" vertex="1" parent="1">'
                f'<mxGeometry x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" height="{b["h"]}" as="geometry"/></mxCell>')
        for i, e in enumerate(self.edges):
            style = ("endArrow=block;endFill=1;html=1;rounded=0;fontSize=11;"
                     f"strokeWidth={e['width']};labelBackgroundColor=#FFFFFF;")
            if e["both"]:
                style += "startArrow=block;startFill=1;"
            if e["dashed"]:
                style += "dashed=1;"
            (sx, sy), (tx, ty) = e["pts"][0], e["pts"][-1]
            mids = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in e["pts"][1:-1])
            arr = f'<Array as="points">{mids}</Array>' if mids else ""
            lbl = escape(e["label"], {'"': "&quot;"})
            if e["lp"] and e["label"]:
                # free-standing text cell at the requested label position
                cells.append(
                    f'<mxCell id="l{i}" value="{lbl}" style="text;html=1;fontSize=11;fontFamily=Arial;'
                    f'align=center;verticalAlign=middle;labelBackgroundColor=#FFFFFF;" vertex="1" parent="1">'
                    f'<mxGeometry x="{e["lp"][0] - 40}" y="{e["lp"][1] - 8}" width="80" height="16" as="geometry"/></mxCell>')
                lbl = ""
            cells.append(
                f'<mxCell id="e{i}" value="{lbl}" style="{style}" edge="1" parent="1">'
                f'<mxGeometry relative="1" as="geometry">'
                f'<mxPoint x="{sx}" y="{sy}" as="sourcePoint"/>'
                f'<mxPoint x="{tx}" y="{ty}" as="targetPoint"/>{arr}</mxGeometry></mxCell>')
        return ('<mxfile host="gen_diagrams.py"><diagram name="%s" id="%s">'
                '<mxGraphModel dx="%d" dy="%d" grid="1" gridSize="10" page="1" '
                'pageWidth="%d" pageHeight="%d"><root>%s</root></mxGraphModel>'
                '</diagram></mxfile>\n') % (self.name, self.name, self.w, self.h,
                                            self.w, self.h, "".join(cells))

    # --------------------------------------------------------------------- svg
    def to_svg(self):
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
             f'viewBox="0 0 {self.w} {self.h}" font-family="Arial, Helvetica, sans-serif">',
             '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
             'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
             'fill="#000"/></marker></defs>',
             f'<rect width="{self.w}" height="{self.h}" fill="#FFFFFF"/>']
        # containers first so that children are drawn on top
        for b in sorted(self.boxes, key=lambda b: not b["container"]):
            fill, stroke = _fill(b)
            o.append(f'<rect data-box="{b["id"]}" data-container="{int(b["container"])}" '
                     f'x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" height="{b["h"]}" '
                     f'fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
            lines = b["label"].split("\n")
            lh = b["font"] + 3
            if b["container"]:
                y0 = b["y"] + lh + 2
            else:
                y0 = b["y"] + b["h"] / 2 - (len(lines) - 1) * lh / 2 + b["font"] / 3
            for k, ln in enumerate(lines):
                if not ln.strip():
                    continue
                weight = "bold" if k == 0 else "normal"
                o.append(f'<text data-owner="{b["id"]}" x="{b["x"] + b["w"] / 2}" y="{y0 + k * lh}" text-anchor="middle" '
                         f'font-size="{b["font"]}" font-weight="{weight}">{escape(ln)}</text>')
        for i, e in enumerate(self.edges):
            d = " ".join(f"{x},{y}" for x, y in e["pts"])
            dash = ' stroke-dasharray="6,4"' if e["dashed"] else ""
            start = ' marker-start="url(#a)"' if e["both"] else ""
            o.append(f'<polyline data-edge="{i}" points="{d}" fill="none" stroke="#000" stroke-width="{e["width"]}"'
                     f'{dash} marker-end="url(#a)"{start}/>')
            if e["label"]:
                if e["lp"]:
                    mx, my = e["lp"]
                else:
                    (x1, y1), (x2, y2) = e["pts"][0], e["pts"][1]
                    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
                    if y1 == y2:      # horizontal: label above the line, arrowheads stay visible
                        my -= 12
                tw = 6.2 * len(e["label"]) + 6
                o.append(f'<rect data-lblbg="{i}" x="{mx - tw / 2}" y="{my - 8}" width="{tw}" height="15" fill="#FFFFFF"/>')
                o.append(f'<text data-label="{i}" x="{mx}" y="{my + 4}" text-anchor="middle" font-size="11" '
                         f'fill="#000">{escape(e["label"])}</text>')
        o.append("</svg>\n")
        return "\n".join(o)

    def save(self):
        with open(os.path.join(OUT, self.name + ".drawio"), "w") as f:
            f.write(self.to_drawio())
        with open(os.path.join(OUT, self.name + ".svg"), "w") as f:
            f.write(self.to_svg())


# =============================================================== HAS top-level
def has_top():
    d = Diagram("has_pulp_top", 1160, 760)
    d.box("pulp", 10, 10, 1140, 740, "pulp (top-level)  —  rtl/pulp/pulp.sv", "top", True, 14)
    d.box("pads", 30, 50, 1100, 50, "pad_frame  (73 pad I/O, pad_functional_pd/pu)", "safe")
    d.box("safe", 30, 130, 260, 590, "safe_domain\n(always-on)", "safe", True)
    d.box("padc", 50, 180, 220, 70, "pad_control\npad mux / pad cfg", "safe")
    d.box("rst", 50, 270, 220, 60, "rstgen\nPOR sync (ref_clk)", "safe")
    d.box("slow", 50, 350, 220, 60, "slow_clk = ref_clk\n(ASIC) / divider (FPGA)", "safe")
    d.box("tst", 50, 430, 220, 60, "DFT tie-off\ntest_mode = 0", "safe")
    d.box("soc", 320, 130, 400, 590, "soc_domain  →  pulp_soc", "soc", True)
    d.box("fc", 340, 170, 170, 70, "FC subsystem\nCV32E40P / Ibex\n+ FC HWPE", "soc", font=11)
    d.box("dbg", 530, 170, 170, 70, "Debug\ndmi_jtag + dm_top\n+ PULP TAP", "dbg", font=11)
    d.box("ico", 340, 270, 360, 60, "SoC interconnect (TCDM xbar + AXI xbar)", "bus")
    d.box("l2", 340, 360, 170, 70, "L2 RAM 512 KiB\n(4 interleaved)\n+ 2×32 KiB private", "mem", font=11)
    d.box("rom", 530, 360, 170, 70, "Boot ROM\n0x1A00_0000", "mem")
    d.box("apb", 340, 460, 360, 40, "AXI-Lite → APB  (periph_bus_wrap)", "bus")
    d.box("per", 340, 520, 360, 90, "SoC peripherals: FLL, GPIO, uDMA, SoC ctrl,\nadv timer, event gen, FC EU, timer, HWPE cfg", "per", font=11)
    d.box("crg", 340, 630, 360, 70, "soc_clk_rst_gen\n3× FLL (SoC / PER / CLUSTER)", "soc")
    d.box("cl", 760, 130, 370, 590, "cluster_domain  →  pulp_cluster", "cluster", True)
    d.box("cores", 780, 170, 330, 60, "8× RISC-V core (CV32E40P) + shared FPU", "cluster")
    d.box("ic", 780, 250, 330, 50, "Hierarchical I-cache 4 KiB", "cluster")
    d.box("lic", 780, 320, 330, 50, "HCI / logarithmic interconnect", "bus")
    d.box("tcdm", 780, 390, 330, 50, "TCDM L1 64 KiB, 16 banks", "mem")
    d.box("dma", 780, 460, 160, 60, "MCHAN DMA\n(cluster DMA)", "cluster")
    d.box("hwpe", 950, 460, 160, 60, "HWPE\n(MAC engine)", "cluster")
    d.box("eu", 780, 540, 160, 60, "Event Unit\n+ timer + ctrl", "cluster")
    d.box("cbus", 950, 540, 160, 60, "Cluster AXI bus\n(axi_xbar)", "bus")
    d.box("cdc", 780, 630, 330, 70, "AXI CDC (gray FIFO)\nC2S 64-bit / S2C 32-bit", "bus")
    d.edge([(160, 100), (160, 130)], both=True)
    d.edge([(520, 100), (520, 130)], both=True)
    d.edge([(290, 215), (320, 215)], "pad cfg/mux", both=True)
    d.edge([(720, 665), (780, 665)], "async AXI", both=True)
    d.edge([(720, 600), (760, 600)], "clk / rstn / evt")
    return d


def has_clock():
    d = Diagram("has_clock_reset", 1100, 470)
    d.box("xtal", 20, 60, 130, 50, "pad_xtal_in\nref_clk", "ext")
    d.box("rstp", 20, 300, 130, 50, "pad_reset_n", "ext")
    d.box("safe", 190, 20, 210, 430, "safe_domain", "safe", True)
    d.box("slow", 210, 60, 170, 50, "slow_clk_o", "safe")
    d.box("rg", 210, 300, 170, 50, "rstgen (ref_clk)\nrst_no / rstn_por", "safe")
    d.box("crg", 440, 20, 330, 430, "soc_clk_rst_gen", "soc", True)
    d.box("f1", 460, 60, 130, 45, "FLL SoC", "soc")
    d.box("f2", 460, 130, 130, 45, "FLL PER", "soc")
    d.box("f3", 460, 200, 130, 45, "FLL CLUSTER", "soc")
    d.box("m1", 620, 60, 130, 45, "clk mux2", "soc")
    d.box("m2", 620, 130, 130, 45, "clk mux2", "soc")
    d.box("m3", 620, 200, 130, 45, "clk mux2", "soc")
    d.box("r1", 460, 300, 130, 50, "rstgen SoC", "soc")
    d.box("r2", 620, 300, 130, 50, "rstgen Cluster", "soc")
    d.box("o1", 810, 60, 270, 45, "soc_clk → FC, L2, interconnect, APB", "soc", font=11)
    d.box("o2", 810, 130, 270, 45, "per_clk → uDMA peripherals", "per", font=11)
    d.box("o3", 810, 200, 270, 45, "cluster_clk → pulp_cluster", "cluster", font=11)
    d.box("o4", 810, 300, 270, 50, "soc_rstn / cluster_rstn", "top", font=11)
    d.box("sel", 460, 390, 290, 40, "sel_fll_clk_i (bypass: ref_clk)", "dbg", font=11)
    d.edge([(150, 85), (210, 85)])
    d.edge([(150, 325), (210, 325)])
    d.edge([(380, 85), (460, 85)], "ref")
    for y in (82, 152, 222):
        d.edge([(590, y), (620, y)])
        d.edge([(750, y), (810, y)])
    d.edge([(380, 325), (460, 325)])
    d.edge([(590, 325), (620, 325)])
    d.edge([(750, 325), (810, 325)])
    d.edge([(605, 390), (605, 265), (685, 265), (685, 245)], dashed=True, width=1)
    return d


def has_memmap():
    d = Diagram("has_memory_map", 760, 640)
    rows = [
        ("0x0000_0000", "Cluster alias (0x0000_0000–0x003F_FFFF)", "cluster"),
        ("0x1000_0000", "Cluster TCDM L1 64 KiB (0x1000_0000)", "mem"),
        ("0x1020_0000", "Cluster peripherals (0x1020_0000–0x1020_3FFF)", "cluster"),
        ("0x1A00_0000", "Boot ROM (0x1A00_0000–0x1A03_FFFF)", "mem"),
        ("0x1A10_0000", "SoC APB peripherals (0x1A10_0000–0x1A12_0008)", "per"),
        ("0x1A11_0000", "Debug Module (0x1A11_0000–0x1A11_FFFF)", "dbg"),
        ("0x1C00_0000", "L2 private bank 0 – 32 KiB", "mem"),
        ("0x1C00_8000", "L2 private bank 1 – 32 KiB", "mem"),
        ("0x1C01_0000", "L2 interleaved – 512 KiB (to 0x1C08_FFFF)", "mem"),
    ]
    d.box("t", 10, 10, 740, 30, "PULP system memory map (32-bit address space)", "top", font=14)
    for i, (a, n, k) in enumerate(rows):
        y = 60 + i * 62
        d.box(f"a{i}", 20, y, 150, 50, a, "ext", font=12)
        d.box(f"r{i}", 190, y, 550, 50, n, k, font=12)
    return d


# ===================================================================== HDS 01
def hds_top():
    d = Diagram("hds01_top_safe_domain", 1140, 520)
    d.box("io", 20, 20, 160, 480, "Chip pads\n(pad_*)\nSPI, UART, CAM,\nSDIO, I2C×2, I2S,\nGPIO[31:0],\nHyperBus,\nJTAG, bootsel,\nreset_n, xtal", "ext", font=11)
    d.box("pf", 210, 20, 150, 480, "pad_frame\n\npad_functional_pd/pu\nOEN = ~oe\nPEN = ~cfg[0]", "safe", font=11)
    d.box("sd", 470, 20, 330, 480, "safe_domain", "safe", True)
    d.box("pc", 490, 60, 290, 170, "pad_control\n\nfunctional mux 4:1 / pad\n(pad_mux_i[127:0])\npad_cfg_i[383:0] → pad_cfg_o[72:0][5:0]\nGPIO / I2C / SPI / SDIO / I2S /\nUART / CAM / HyperBus routing", "safe", font=11)
    d.box("rg", 490, 260, 290, 60, "rstgen (ref_clk_i)\nrst_ni → rstn_por", "safe")
    d.box("sc", 490, 340, 290, 60, "slow_clk_o\n(ASIC: ref_clk; FPGA: fpga_slow_clk_gen)", "safe", font=11)
    d.box("df", 490, 420, 290, 60, "DFT outputs tied 0\ntest_mode / test_clk / dft_cg_en", "safe", font=11)
    d.box("soc", 900, 20, 220, 300, "soc_domain\n\nperipheral I/O\npad_cfg_o / pad_mux_o\ngpio_out/dir/cfg\njtag_*", "soc", font=11)
    d.box("cl", 900, 360, 220, 140, "cluster_domain\n\nAXI async + events", "cluster", font=11)
    d.edge([(180, 260), (210, 260)], both=True)
    d.edge([(360, 145), (490, 145)], "in/out/oe + cfg", both=True)
    d.edge([(780, 145), (900, 145)], "peripheral signals", both=True)
    d.edge([(780, 290), (900, 290)], "rstn_por")
    d.edge([(1010, 320), (1010, 360)], "CDC", both=True)
    return d


# ===================================================================== HDS 02
def hds_soc():
    d = Diagram("hds02_soc_domain", 1180, 700)
    d.box("ps", 10, 10, 1160, 680, "pulp_soc", "soc", True, 14)
    d.box("fc", 30, 50, 260, 150, "fc_subsystem\n\nCV32E40P (RV32IMC + Zfinx + Xpulp)\nor Ibex (CORE_TYPE)\napb_interrupt_cntrl (FC EU)\nfc_hwpe (optional)", "soc", font=11)
    d.box("dbg", 310, 50, 260, 150, "Debug\n\ndmi_jtag (DTM)\ndm_top (Debug Module)\nlint_jtag_wrap (PULP TAP)\n→ SBA master", "dbg", font=11)
    d.box("udma", 590, 50, 260, 150, "uDMA subsystem\n(in soc_peripherals)\nRX / TX L2 masters", "per", font=11)
    d.box("cdcm", 870, 50, 280, 150, "axi_cdc_dst  (cluster→SoC)\naxi_cdc_src  (SoC→cluster)\ncdc_fifo_gray_src (events)\nedge_propagator_rx", "bus", font=11)
    d.box("ico", 30, 240, 1120, 190, "soc_interconnect_wrap", "bus", True)
    d.box("a64", 870, 280, 260, 60, "axi64_2_lint32_wrap\n64-bit AXI → 4× TCDM", "bus", font=11)
    d.box("dmx", 50, 280, 800, 60, "tcdm_demux (per master)\nL2 rules: priv/ROM | interleaved | AXI", "bus", font=11)
    d.box("ilx", 50, 360, 250, 50, "interleaved_crossbar", "bus", font=11)
    d.box("ctx", 320, 360, 250, 50, "contiguous_crossbar", "bus", font=11)
    d.box("lax", 590, 360, 260, 50, "lint2axi → axi_xbar_intf", "bus", font=11)
    d.box("a2l", 870, 360, 260, 50, "axi_to_axi_lite → axi_lite_to_apb", "bus", font=11)
    d.box("l2i", 30, 470, 270, 70, "l2_ram_multi_bank\n4× interleaved bank\n(4×128 KiB)", "mem", font=11)
    d.box("l2p", 320, 470, 140, 70, "2× private\nbank 32 KiB", "mem", font=11)
    d.box("rom", 470, 470, 110, 70, "boot_rom\n8K × 32", "mem", font=11)
    d.box("axo", 600, 470, 250, 70, "AXI master → cluster\n(0x1000_0000–0x103F_FFFF)", "cluster", font=11)
    d.box("per", 870, 470, 280, 120, "soc_peripherals\n(periph_bus_wrap APB node)\nFLL if, GPIO, uDMA cfg,\nsoc_ctrl, adv_timer, event gen,\nFC EU, timer, HWPE, stdout, DM, dummy", "per", font=10)
    d.box("crg", 30, 590, 550, 80, "soc_clk_rst_gen  +  apb2per (FLL config)\nsoc_clk / per_clk / cluster_clk, soc_rstn / cluster_rstn", "soc", font=11)
    d.box("cle", 600, 590, 250, 80, "Cluster control\nfetch_en, boot_addr, pow,\nbyp, irq, dbg_irq", "cluster", font=11)
    for x in (160, 440, 720):
        d.edge([(x, 200), (x, 280)])
    d.edge([(1000, 200), (1000, 280)])
    d.edge([(165, 410), (165, 470)])
    d.edge([(390, 410), (390, 470)])
    d.edge([(525, 410), (525, 470)])
    d.edge([(720, 410), (720, 470)])
    d.edge([(1000, 410), (1000, 470)])
    for x in (175, 445, 720):
        d.edge([(x, 340), (x, 360)], width=1)
    d.edge([(850, 385), (870, 385)], "periph", lp=(860, 349))
    return d


# ===================================================================== HDS 03
def hds_per():
    d = Diagram("hds03_soc_peripherals", 1160, 600)
    d.box("apb", 20, 20, 1120, 50, "APB node  (periph_bus_wrap, 1A10_0000 – 1A12_0008)", "bus")
    names = [("FLL if\n1A10_0000", "soc"), ("GPIO\n1A10_1000", "per"), ("uDMA cfg\n1A10_2000", "per"),
             ("SoC ctrl\n1A10_4000", "per"), ("ADV timer\n1A10_5000", "per"),
             ("Event gen\n1A10_6000", "per"), ("FC EU\n1A10_9000", "soc"), ("Timer\n1A10_B000", "per"),
             ("FC HWPE\n1A10_C000", "soc"), ("Stdout\n1A10_F000", "dbg"), ("Debug\n1A11_0000", "dbg")]
    w = 96
    for i, (n, k) in enumerate(names):
        x = 20 + i * (w + 6.4)
        d.box(f"p{i}", x, 110, w, 60, n, k, font=10)
        d.edge([(x + w / 2, 70), (x + w / 2, 110)], width=1)
    d.box("ud", 20, 220, 760, 360, "udma_subsystem", "per", True)
    d.box("core", 40, 260, 260, 150, "udma_core\nRX/TX channel arbiter\nper-channel addr/size/cfg\nL2 RX port, L2 TX port\nTRANS_SIZE = 20 bit", "per", font=11)
    chans = ["UART ×1", "QSPI master ×1", "I2C ×2", "SDIO ×1", "I2S ×1", "Camera ×1",
             "Filter ×1", "HyperBus ×1 (8 ch)", "Ext per (opt)"]
    for i, n in enumerate(chans):
        col, row = i % 3, i // 3
        d.box(f"c{i}", 320 + col * 150, 260 + row * 55, 140, 45, n, "per", font=11)
    d.box("l2", 40, 450, 260, 50, "L2 via SoC interconnect\n(tcdm_udma_rx / tcdm_udma_tx)", "mem", font=11)
    d.box("ev", 320, 450, 440, 110, "Events\nper-channel RX/TX done + peripheral events\n→ soc_event_generator → FC EU / cluster\n(async event FIFO)", "per", font=11)
    d.edge([(170, 410), (170, 450)], both=True)
    d.edge([(300, 335), (320, 335)], both=True)
    d.box("sevt", 820, 220, 320, 160, "soc_event_generator\n\nevent FIFO + arbiter\nSW events, timer events\n→ FC (APB EU irq)\n→ cluster event bus", "per", font=11)
    d.box("sctl", 820, 400, 320, 180, "apb_soc_ctrl\n\nINFO, BOOTADDR, FETCHEN\nPADFUN0..3, PADCFG0..15\nJTAGREG, CORESTATUS (EOC)\nBOOTSEL, CLKSEL\nCLUSTER_CTRL / IRQ / BOOT_ADDR", "per", font=11)
    d.edge([(760, 505), (820, 300)])
    return d


# ===================================================================== HDS 04
def hds_cluster():
    d = Diagram("hds04_cluster", 1180, 760)
    d.box("cl", 10, 10, 1160, 740, "pulp_cluster  (cluster_domain)", "cluster", True, 14)
    d.box("cr", 30, 50, 560, 130, "core_region ×8", "cluster", True)
    for i in range(4):
        d.box(f"c{i}", 45 + i * 135, 80, 125, 40, f"core {2*i}/{2*i+1}", "cluster", font=11)
    d.box("cdm", 45, 130, 530, 40, "riscv_core / ibex  •  core_demux  •  periph_demux", "cluster", font=11)
    d.box("fpu", 610, 50, 260, 60, "shared_fpu_cluster / apu_cluster\n(CLUST_SHARED_FP = 2)", "cluster", font=11)
    d.box("ic", 610, 120, 260, 60, "icache_hier_top 4 KiB\nL1 private + L1.5 shared", "cluster", font=11)
    d.box("ctl", 890, 50, 260, 130, "cluster_clock_gate\nrstgen\nCDC events (gray FIFO)\nedge_propagator_tx", "cluster", font=11)
    d.box("lic", 30, 220, 560, 70, "cluster_interconnect_wrap (HCI)\nlog interconnect cores + DMA ↔ TCDM, HWPE shallow port", "bus", font=11)
    d.box("xpe", 610, 220, 260, 70, "xbar_pe_wrap\nperipheral crossbar\naddr[13:10] → slave ID", "bus", font=11)
    d.box("cbus", 890, 220, 260, 70, "cluster_bus_wrap (axi_xbar)\n4 slave × 3 master", "bus", font=11)
    d.box("tcdm", 30, 330, 560, 60, "tcdm_banks_wrap: 16 bank × 4 KiB = 64 KiB (word-interleaved)", "mem", font=11)
    d.box("dma", 30, 430, 270, 80, "dmac_wrap (MCHAN)\nNB_DMAS = 4, 8 outstanding\nTCDM ↔ AXI", "cluster", font=11)
    d.box("hwpe", 320, 430, 270, 80, "hwpe_subsystem\n(MAC engine, 4 port HCI)", "cluster", font=11)
    d.box("per", 610, 330, 260, 180, "cluster_peripherals\n\n0 EOC\n1 timer\n2–3 event unit\n4 HWPE cfg\n5 I-cache ctrl\n6 DMA (cluster)  7 DMA (FC)\n9 ext (→ error)   10 error", "cluster", font=10)
    d.box("a2m", 890, 330, 260, 50, "axi2mem_wrap → TCDM", "bus", font=11)
    d.box("a2p", 890, 390, 260, 50, "axi2per_wrap → periph xbar", "bus", font=11)
    d.box("p2a", 890, 450, 260, 60, "per2axi_wrap\ncore → AXI (SoC / L2)", "bus", font=11)
    d.box("cdc", 30, 550, 1120, 60, "axi_cdc_src (C2S, 64-bit)  •  axi_cdc_dst (S2C, 32-bit)  •  axi_dw_converter  •  cdc_fifo_gray_dst (SoC events)", "bus", font=11)
    d.box("soc", 30, 660, 1120, 70, "soc_domain (pulp_soc)", "soc", font=13)
    d.edge([(310, 180), (310, 220)], both=True)
    d.edge([(310, 290), (310, 330)], both=True)
    d.edge([(165, 430), (165, 390)], both=True)
    d.edge([(455, 430), (455, 390)], both=True)
    d.edge([(590, 255), (610, 255)])
    d.edge([(740, 290), (740, 330)])
    d.edge([(1020, 290), (1020, 330)])
    d.edge([(1020, 510), (1020, 550)], both=True)
    d.edge([(590, 610), (590, 660)], both=True)
    return d


# ===================================================================== HDS 05
def hds_debug():
    d = Diagram("hds05_debug", 1120, 460)
    d.box("tdi", 20, 70, 110, 50, "pad TDI\nTCK TMS TRST", "ext", font=11)
    d.box("dtm", 170, 50, 230, 90, "TAP #1: dmi_jtag (DTM)\nIDCODE 0x249511C3", "dbg", font=11)
    d.box("tap", 170, 220, 230, 90, "TAP #2: jtag_tap_top\n(tap_top, jtag_pulp)\nconfreg[8:0], memory chain", "dbg", font=11)
    d.box("tdo", 20, 240, 110, 50, "pad TDO", "ext", font=11)
    d.box("dm", 450, 30, 260, 140, "dm_top (riscv-dbg 0.4.1)\n\nDMI regs, abstract cmd,\nprogram buffer\nslave @ 0x1A11_0000\nSBA master", "dbg", font=11)
    d.box("lj", 450, 220, 260, 90, "lint_jtag_wrap\n(adv_dbg_if)\nJTAG \u2192 TCDM master", "dbg", font=11)
    d.box("arb", 450, 360, 260, 70, "tcdm_arbiter_2x1\nfixed prio: bus_0 (PULP TAP) > bus_1 (SBA)", "bus", font=11)
    d.box("fc", 780, 30, 320, 60, "FC core: debug_req[0x3E0]", "soc", font=11)
    d.box("cl", 780, 110, 320, 60, "cluster core 0..7: dbg_irq_valid", "cluster", font=11)
    d.box("ico", 780, 360, 320, 70, "SoC interconnect (tcdm_debug)\nL2 / APB / cluster", "bus", font=11)
    d.box("sc", 780, 220, 320, 90, "confreg[7:0] \u2194 apb_soc_ctrl.JTAGREG\nconfreg[8] \u2192 sel_fll_clk (FLL bypass)", "per", font=11)
    d.edge([(130, 95), (170, 95)], "TDI")
    d.edge([(285, 140), (285, 220)], "int_td")
    d.edge([(170, 265), (130, 265)], "TDO")
    d.edge([(400, 95), (450, 95)], "DMI")
    d.edge([(710, 60), (780, 60)])
    d.edge([(710, 140), (780, 140)])
    d.edge([(400, 265), (450, 265)])
    d.edge([(400, 235), (425, 235), (425, 200), (760, 200), (760, 245), (780, 245)], both=True)
    d.edge([(580, 310), (580, 360)], "bus_0")
    d.edge([(730, 170), (730, 340), (690, 340), (690, 360)], dashed=True)
    d.edge([(710, 395), (780, 395)])
    return d


# ===================================================================== HDS 06
def hds_mchan():
    d = Diagram("hds06_mchan", 1160, 560)
    d.box("top", 10, 10, 1140, 540, "dmac_wrap \u2192 mchan (NB_CTRLS = 10, NB_TRANSFERS = 16)", "cluster", True, 14)
    d.box("cores", 30, 60, 220, 90, "8 \u00d7 core ctrl port\n(demux 0x1020_7800)\nXBAR_TCDM_BUS", "cluster", font=11)
    d.box("cl", 30, 170, 220, 60, "cluster ctrl port\n(periph xbar 0x1020_1800)", "cluster", font=11)
    d.box("fc", 30, 250, 220, 60, "FC ctrl port\n(periph xbar 0x1020_1C00)", "soc", font=11)
    d.box("ctrl", 300, 60, 330, 250, "ctrl_unit", "cluster", True)
    d.box("fsm", 320, 95, 140, 70, "ctrl_if / ctrl_fsm\n\u00d7 NB_CTRLS", "cluster", font=11)
    d.box("alloc", 470, 95, 140, 70, "trans_allocator\n16 transfer ID", "cluster", font=11)
    d.box("q", 320, 180, 140, 55, "trans_queue\n(per ctrl, depth 2)", "cluster", font=10)
    d.box("twd", 470, 180, 140, 55, "twd_trans_queue\n+ splitter (2D)", "cluster", font=10)
    d.box("arb", 320, 245, 290, 50, "trans_arbiter (RR) \u2192 global queue (16)", "bus", font=11)
    d.box("tu", 680, 60, 200, 110, "trans_unit\ntrans_aligner\ntrans_buffers", "cluster", font=11)
    d.box("tcdm", 680, 200, 200, 110, "tcdm_unit\ntcdm_tx_if / rx_if\n4 \u00d7 32-bit TCDM", "cluster", font=11)
    d.box("ext", 920, 60, 210, 250, "ext_unit\n\next_tx_if / ext_rx_if\nAW/W/B/AR/R buffers\next_tid_gen\n8 outstanding burst\nburst 256 B", "cluster", font=11)
    d.box("hci", 680, 380, 200, 60, "HCI \u2192 TCDM banks", "mem", font=11)
    d.box("axi", 920, 380, 210, 60, "AXI 64-bit \u2192 cluster_bus\n\u2192 C2S \u2192 L2", "bus", font=11)
    d.box("sync", 300, 360, 330, 120, "synch_unit\n\nterm_event_o[8], term_irq_o[8] \u2192 EU (dma bit 8/9)\nterm_event_pe / term_irq_pe \u2192 SoC (edge prop.)\nterm_event_cl / term_irq_cl", "cluster", font=11)
    d.edge([(250, 105), (320, 130)])
    d.edge([(250, 200), (300, 200)])
    d.edge([(250, 280), (300, 280)])
    d.edge([(630, 270), (680, 270)])
    d.edge([(630, 115), (680, 115)])
    d.edge([(880, 115), (920, 115)], both=True)
    d.edge([(780, 170), (780, 200)], both=True)
    d.edge([(780, 310), (780, 380)], both=True)
    d.edge([(1025, 310), (1025, 380)], both=True)
    d.edge([(465, 310), (465, 360)])
    return d


# ===================================================================== HDS 07
def hds_eu():
    d = Diagram("hds07_event_unit", 1160, 600)
    d.box("top", 10, 10, 1140, 580, "event_unit_top (event_unit_flex 1.4.1)", "cluster", True, 14)
    d.box("bus", 30, 60, 270, 70, "speriph_slave (0x1020_0800)\n\u2192 periph_FIFO_id (pipeline)", "bus", font=11)
    d.box("dmx", 30, 150, 270, 70, "eu_direct_link[8]\n(core demux 0x1020_7C00)", "bus", font=11)
    d.box("mux", 330, 60, 250, 160, "event_unit_interface_mux\n\naddr[10:7] \u2192 core / barrier /\nSW trig / SoC FIFO\nbarrier arb: ff1 (fixed prio)", "bus", font=11)
    d.box("core", 620, 60, 250, 230, "event_unit_core \u00d7 8\n\nevent_mask, irq_mask\nevent_buffer (32 bit)\nsw_events_mask\nclock FSM:\nACTIVE / SLEEP /\nIRQ_WHILE_SLEEP\n\u2192 core_clock_en_o\n\u2192 irq_req / irq_id", "cluster", font=11)
    d.box("barr", 330, 250, 250, 60, "hw_barrier_unit \u00d7 8\ntrigger / target mask", "cluster", font=11)
    d.box("mut", 330, 330, 250, 50, "hw_mutex_unit \u00d7 1 (32-bit msg)", "cluster", font=11)
    d.box("dis", 330, 400, 250, 50, "hw_dispatch (FIFO 8)", "cluster", font=11)
    d.box("trg", 330, 470, 250, 50, "interc_sw_evt_trig (8 SW event)", "cluster", font=11)
    d.box("soc", 620, 330, 250, 70, "soc_periph_fifo (depth 8)\n\u2190 SoC event 8-bit (CDC FIFO)", "soc", font=11)
    d.box("map", 620, 420, 250, 100, "cluster_event_map\nDMA, timer, HWPE, cluster evt\n\u2192 32-bit event line / core", "cluster", font=11)
    d.box("cores", 910, 60, 220, 230, "8 \u00d7 RISC-V core\n\nclock gate (core_region)\nirq_req / irq_id / ack\ndebug_req (pass-through)\ncore_busy", "cluster", font=11)
    d.edge([(300, 95), (330, 95)])
    d.edge([(300, 185), (330, 185)])
    d.edge([(580, 140), (620, 140)], both=True)
    d.edge([(455, 220), (455, 250)], both=True)
    d.edge([(745, 330), (745, 290)])
    d.edge([(870, 470), (890, 470), (890, 270), (870, 270)])
    d.edge([(580, 280), (600, 280), (600, 270), (620, 270)])
    d.edge([(870, 175), (910, 175)], both=True)
    return d


# ===================================================================== HDS 08
def hds_ccu():
    d = Diagram("hds08_cluster_control_unit", 1100, 440)
    d.box("bus", 20, 40, 220, 70, "speriph_slave[0]\n0x1020_0000\n(XBAR_PERIPH_BUS)", "bus", font=11)
    d.box("ext", 20, 170, 220, 100, "fetch_en_i = 0\nen_sa_boot_i = 0\n(tied in cluster_domain)", "ext", font=11)
    d.box("ccu", 280, 20, 420, 400, "cluster_control_unit", "cluster", True)
    d.box("dec", 300, 60, 180, 70, "addr[7:6], [5:3]\ndecoder\ngnt = 1, rvalid +1 cycle", "cluster", font=10)
    d.box("fsm", 300, 160, 180, 100, "boot FSM\nRESET\u2192BOOT\u2192\nWAIT_FETCH\u2192LIMBO", "cluster", font=11)
    d.box("regs", 500, 60, 180, 340, "Registers\n\nEOC\nFETCH_EN[7:0]\nEVENT\nHCI_CTRL / HWPE_EN\nFREGFILE_DIS\nCLUSTER_CG_EN\nDBG_RESUME / STATUS\nDBG_HALT_MASK\nBOOT_ADDR[0..7]\nTCDM_ARB_POLICY[1:0]", "cluster", font=11)
    d.box("dbg", 300, 290, 180, 110, "debug halt logic\nrising edge of\n|(halted & mask)\n\u2192 core_halt_o", "dbg", font=11)
    d.box("o1", 760, 63, 320, 44, "fetch_enable_o[8], boot_addr_o[8] \u2192 cores", "cluster", font=11)
    d.box("o2", 760, 123, 320, 44, "eoc_o \u2192 SoC / tb", "soc", font=11)
    d.box("o3", 760, 183, 320, 44, "cluster_cg_en_o \u2192 cluster_clock_gate", "cluster", font=11)
    d.box("o4", 760, 243, 320, 44, "hci_ctrl_o, hwpe_en_o, TCDM_arb_policy_o", "bus", font=11)
    d.box("o5", 760, 303, 320, 44, "fregfile_disable_o \u2192 cores (FPU RF)", "cluster", font=11)
    d.box("o6", 760, 363, 320, 44, "core_halt_o / core_resume_o (not connected)", "dbg", font=10)
    d.edge([(240, 75), (300, 95)])
    d.edge([(240, 220), (300, 210)])
    d.edge([(480, 95), (500, 95)])
    d.edge([(480, 210), (500, 210)])
    for k in range(6):
        d.edge([(680, 85 + 60 * k), (760, 85 + 60 * k)], width=1)
    return d


if __name__ == "__main__":
    for fn in (has_top, has_clock, has_memmap, hds_top, hds_soc, hds_per, hds_cluster, hds_debug,
               hds_mchan, hds_eu, hds_ccu):
        dg = fn()
        dg.save()
        print("wrote", dg.name)
