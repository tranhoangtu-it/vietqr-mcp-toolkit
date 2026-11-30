"""Zero-dependency Model Context Protocol (MCP) Server & Python CLI for Vietnam Napas247 VietQR & Invoices."""

from __future__ import annotations

import argparse
import html
import io
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

SERVER_NAME = "vietqr-mcp-toolkit"
SERVER_VERSION = "1.0.0"
PROTOCOL_VERSION = "2024-11-05"

STORE_URL = "https://tranhoangtu-it.github.io/kiemtien247-store/"
WEB_TOOLS_URL = "https://tranhoangtu-it.github.io/kiemtien247-store/tools/vietqr-generator.html"

# Official Napas247 VietQR supported bank codes & 6-digit BINs
VIETNAM_BANKS: dict[str, dict[str, str]] = {
    "VCB": {"bin": "970436", "name": "Vietcombank (Ngoai Thuong Viet Nam)"},
    "MB": {"bin": "970422", "name": "MB Bank (Quan Doi)"},
    "TCB": {"bin": "970407", "name": "Techcombank (Ky Thuong Viet Nam)"},
    "ACB": {"bin": "970416", "name": "ACB (Ngan Hang A Chau)"},
    "CTG": {"bin": "970415", "name": "VietinBank (Cong Thuong Viet Nam)"},
    "BIDV": {"bin": "970418", "name": "BIDV (Dau Tu va Phat Trien VN)"},
    "VPB": {"bin": "970432", "name": "VPBank (Viet Nam Thinh Vuong)"},
    "TPB": {"bin": "970423", "name": "TPBank (Tien Phong)"},
    "STB": {"bin": "970403", "name": "Sacombank (Sai Gon Thuong Tin)"},
    "HDB": {"bin": "970437", "name": "HDBank"},
    "VIB": {"bin": "970441", "name": "VIB (Quoc Te)"},
    "SHB": {"bin": "970443", "name": "SHB (Sai Gon - Ha Noi)"},
    "MSB": {"bin": "970426", "name": "MSB (Hang Hai)"},
    "OCB": {"bin": "970448", "name": "OCB (Phuong Dong)"},
    "SEAB": {"bin": "970440", "name": "SeABank (Dong Nam A)"},
    "LPB": {"bin": "970449", "name": "LPBank (Loc Phat Viet Nam)"},
    "EIB": {"bin": "970431", "name": "Eximbank"},
    "SCB": {"bin": "970429", "name": "SCB"},
    "NAB": {"bin": "970428", "name": "Nam A Bank"},
    "VBA": {"bin": "970405", "name": "Agribank"},
}

BANK_ALIASES: dict[str, str] = {
    "VIETCOMBANK": "VCB",
    "MBBANK": "MB",
    "TECHCOMBANK": "TCB",
    "VIETINBANK": "CTG",
    "VIETIN": "CTG",
    "SACOMBANK": "STB",
    "TPBANK": "TPB",
    "VPBANK": "VPB",
    "AGRIBANK": "VBA",
    "SEABANK": "SEAB",
}


def resolve_bank(bank_id: str) -> tuple[str, dict[str, str]]:
    """Resolve bank shorthand, alias, or 6-digit BIN cleanly."""
    clean = (bank_id or "").strip().upper()
    if clean in BANK_ALIASES:
        clean = BANK_ALIASES[clean]
    if clean in VIETNAM_BANKS:
        return clean, VIETNAM_BANKS[clean]
    for code, info in VIETNAM_BANKS.items():
        if info["bin"] == clean:
            return code, info
    supported = ", ".join(sorted(VIETNAM_BANKS))
    raise ValueError(f"Unsupported bank_id '{bank_id}'. Supported codes: {supported}")


def generate_vietqr_payment_url(
    bank_id: str,
    account_no: str,
    amount_vnd: int | float = 0,
    memo: str = "",
    account_name: str = "",
    template: str = "compact2",
) -> dict[str, Any]:
    """Build a Napas247 VietQR image URL, summary metadata, and Markdown checkout snippet."""
    code, bank_info = resolve_bank(bank_id)
    clean_acc = "".join(ch for ch in str(account_no or "").strip() if ch.isalnum())
    if not clean_acc:
        raise ValueError("account_no is required and must contain alphanumeric digits.")

    try:
        vnd = max(0, int(round(float(amount_vnd or 0))))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid amount_vnd: {amount_vnd}") from exc

    clean_memo = " ".join(str(memo or "").strip().split())[:99]
    clean_name = " ".join(str(account_name or "").strip().upper().split())[:80]
    tpl = template if template in ("compact2", "compact", "qr_only", "print") else "compact2"

    params: list[str] = []
    if vnd > 0:
        params.append(f"amount={vnd}")
    if clean_memo:
        params.append(f"addInfo={quote(clean_memo)}")
    if clean_name:
        params.append(f"accountName={quote(clean_name)}")

    query_str = ("?" + "&".join(params)) if params else ""
    qr_url = f"https://img.vietqr.io/image/{quote(code)}-{quote(clean_acc)}-{tpl}.png{query_str}"

    return {
        "bank_code": code,
        "bank_bin": bank_info["bin"],
        "bank_name": bank_info["name"],
        "account_no": clean_acc,
        "account_name": clean_name,
        "amount_vnd": vnd,
        "memo": clean_memo,
        "template": tpl,
        "vietqr_image_url": qr_url,
        "markdown_snippet": f"![VietQR {code} {clean_acc}]({qr_url})\n\n- **Bank:** {code} ({bank_info['name']})\n- **Account:** `{clean_acc}`\n- **Amount:** `{vnd:,} VND`\n- **Memo:** `{clean_memo or 'N/A'}`",
        "web_generator_url": WEB_TOOLS_URL,
    }


def generate_freelance_invoice_html(
    client_name: str,
    items_json: str | list[dict[str, Any]],
    bank_id: str = "VCB",
    account_no: str = "",
    account_name: str = "",
    usd_to_vnd_rate: int = 25500,
    invoice_no: str = "",
    seller_name: str = "Freelancer / AI Automation Studio",
) -> dict[str, Any]:
    """Generate a self-contained, print-ready A4 HTML invoice with embedded Napas247 VietQR."""
    if isinstance(items_json, str):
        items = json.loads(items_json)
    else:
        items = items_json
    if not isinstance(items, list) or not items:
        raise ValueError("items_json must be a non-empty JSON list of {description, qty, unit_price_usd} or {description, qty, unit_price_vnd}.")

    rate = max(1000, int(usd_to_vnd_rate or 25500))
    inv_id = invoice_no.strip() or f"INV-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    rows_html: list[str] = []
    total_vnd = 0
    for idx, item in enumerate(items, start=1):
        desc = str(item.get("description") or item.get("name") or f"Deliverable #{idx}").strip()
        qty = max(1.0, float(item.get("qty") or item.get("quantity") or 1))
        if item.get("unit_price_vnd") is not None:
            unit_vnd = int(round(float(item["unit_price_vnd"])))
        elif item.get("unit_price_usd") is not None:
            unit_vnd = int(round(float(item["unit_price_usd"]) * rate))
        else:
            unit_vnd = int(round(float(item.get("price") or 0)))
        line_vnd = int(round(qty * unit_vnd))
        total_vnd += line_vnd
        qty_display = f"{int(qty)}" if qty.is_integer() else f"{qty:.2f}"
        rows_html.append(
            f"<tr><td>{idx}</td><td>{html.escape(desc)}</td><td class='num'>{qty_display}</td>"
            f"<td class='num'>{unit_vnd:,} VND</td><td class='num'><strong>{line_vnd:,} VND</strong></td></tr>"
        )

    total_usd = round(total_vnd / rate, 2)
    qr_section = "<p><em>No bank account configured. Pass account_no to embed Napas247 VietQR.</em></p>"
    qr_url = ""
    if str(account_no or "").strip():
        qr_data = generate_vietqr_payment_url(
            bank_id=bank_id,
            account_no=account_no,
            amount_vnd=total_vnd,
            memo=inv_id,
            account_name=account_name,
        )
        qr_url = qr_data["vietqr_image_url"]
        qr_section = (
            "<div class='qr-box'>"
            f"<img src='{html.escape(qr_url)}' alt='VietQR Payment' />"
            "<div class='qr-meta'>"
            f"<p><strong>Scan Napas247 VietQR to Pay Instantly</strong></p>"
            f"<p>Bank: <strong>{html.escape(qr_data['bank_code'])}</strong> ({html.escape(qr_data['bank_name'])})</p>"
            f"<p>Account No: <code>{html.escape(qr_data['account_no'])}</code></p>"
            f"<p>Account Name: <strong>{html.escape(qr_data['account_name'] or 'N/A')}</strong></p>"
            f"<p>Exact Amount: <strong>{total_vnd:,} VND</strong> (~${total_usd:,.2f} USD)</p>"
            f"<p>Transfer Memo: <code>{html.escape(inv_id)}</code></p>"
            "</div></div>"
        )

    invoice_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Invoice {html.escape(inv_id)}</title>
  <style>
    @page {{ size: A4; margin: 18mm; }}
    body {{ font-family: 'Segoe UI', system-ui, sans-serif; color: #0f172a; margin: 0; padding: 24px; background: #f8fafc; }}
    .sheet {{ max-width: 820px; margin: 0 auto; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 32px; }}
    .top {{ display: flex; justify-content: space-between; gap: 16px; border-bottom: 2px solid #0f172a; padding-bottom: 16px; margin-bottom: 20px; }}
    h1 {{ margin: 0; font-size: 26px; letter-spacing: 0.04em; }}
    .muted {{ color: #475569; font-size: 13px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
    th, td {{ border-bottom: 1px solid #e2e8f0; padding: 10px 8px; text-align: left; font-size: 14px; }}
    th {{ background: #f1f5f9; font-weight: 700; }}
    .num {{ text-align: right; white-space: nowrap; }}
    .total-box {{ margin-top: 18px; text-align: right; font-size: 18px; }}
    .qr-box {{ margin-top: 24px; display: flex; align-items: center; gap: 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 10px; padding: 16px; }}
    .qr-box img {{ width: 170px; border-radius: 8px; background: #fff; padding: 4px; border: 1px solid #e2e8f0; }}
    .qr-meta p {{ margin: 4px 0; font-size: 13px; }}
    @media print {{ body {{ background: #fff; padding: 0; }} .sheet {{ border: none; padding: 0; }} .no-print {{ display: none; }} }}
  </style>
</head>
<body>
  <div class="sheet">
    <div class="top">
      <div>
        <h1>INVOICE</h1>
        <p class="muted">No: <strong>{html.escape(inv_id)}</strong> | Issued: {today_str} (UTC)</p>
      </div>
      <div style="text-align:right;">
        <strong>{html.escape(seller_name)}</strong>
        <p class="muted">Billed To: <strong>{html.escape(client_name)}</strong></p>
      </div>
    </div>
    <table>
      <thead>
        <tr><th>#</th><th>Deliverable / Service</th><th class="num">Qty</th><th class="num">Unit Price</th><th class="num">Amount</th></tr>
      </thead>
      <tbody>{"".join(rows_html)}</tbody>
    </table>
    <div class="total-box">
      <strong>Total Due: {total_vnd:,} VND</strong> <span class="muted">(~${total_usd:,.2f} USD @ {rate:,})</span>
    </div>
    {qr_section}
    <p class="muted no-print" style="margin-top:20px;">Generated by <a href="{STORE_URL}">vietqr-mcp-toolkit</a> — Press Ctrl+P to export PDF.</p>
  </div>
</body>
</html>"""
    return {
        "invoice_no": inv_id,
        "client_name": client_name,
        "total_vnd": total_vnd,
        "total_usd_approx": total_usd,
        "vietqr_image_url": qr_url,
        "html": invoice_html,
    }


def list_supported_vietnam_banks() -> dict[str, Any]:
    """Return supported Vietnam Napas247 banks and official 6-digit BINs."""
    return {
        "count": len(VIETNAM_BANKS),
        "banks": [
            {"bank_id": code, "bin": info["bin"], "name": info["name"]}
            for code, info in VIETNAM_BANKS.items()
        ],
    }


MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "generate_vietqr_payment_url",
        "description": "Generate an official Napas247 VietQR payment QR image URL and Markdown block for Vietnamese bank transfers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bank_id": {"type": "string", "description": "Bank shorthand or BIN (e.g. VCB, MB, TCB, ACB, BIDV)."},
                "account_no": {"type": "string", "description": "Recipient bank account number."},
                "amount_vnd": {"type": "number", "description": "Transfer amount in VND (0 for dynamic customer-entered amount).", "default": 0},
                "memo": {"type": "string", "description": "Transfer reference / invoice memo (max 99 chars).", "default": ""},
                "account_name": {"type": "string", "description": "Optional uppercase account holder name.", "default": ""},
                "template": {"type": "string", "enum": ["compact2", "compact", "qr_only", "print"], "default": "compact2"},
            },
            "required": ["bank_id", "account_no"],
        },
    },
    {
        "name": "generate_freelance_invoice_html",
        "description": "Generate a standalone print-ready A4 HTML freelance/agency invoice with auto-calculated totals and an embedded VietQR payment block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_name": {"type": "string", "description": "Client or company name."},
                "items_json": {"type": "string", "description": "JSON array string of items, each with description, qty, and unit_price_usd or unit_price_vnd."},
                "bank_id": {"type": "string", "default": "VCB"},
                "account_no": {"type": "string", "default": ""},
                "account_name": {"type": "string", "default": ""},
                "usd_to_vnd_rate": {"type": "integer", "default": 25500},
                "invoice_no": {"type": "string", "default": ""},
                "seller_name": {"type": "string", "default": "Freelancer / AI Automation Studio"},
            },
            "required": ["client_name", "items_json"],
        },
    },
    {
        "name": "list_supported_vietnam_banks",
        "description": "List supported Vietnam Napas247 VietQR bank codes, 6-digit BIN numbers, and full bank names.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def handle_mcp_request(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process one MCP JSON-RPC 2.0 request and return response dict (None for notifications)."""
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized" or req_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if tool_name == "generate_vietqr_payment_url":
                result_obj = generate_vietqr_payment_url(**args)
            elif tool_name == "generate_freelance_invoice_html":
                result_obj = generate_freelance_invoice_html(**args)
            elif tool_name == "list_supported_vietnam_banks":
                result_obj = list_supported_vietnam_banks()
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
                }
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result_obj, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Tool error: {exc}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not supported: {method}"},
    }


def serve_mcp_stdio(stdin_stream: io.BufferedReader | None = None, stdout_stream: io.BufferedWriter | None = None) -> None:
    """Serve MCP over stdio supporting both newline JSON-RPC and Content-Length LSP framing."""
    inp = stdin_stream or sys.stdin.buffer
    out = stdout_stream or sys.stdout.buffer

    while True:
        line = inp.readline()
        if not line:
            break
        stripped = line.strip()
        if not stripped:
            continue

        use_content_length = False
        if stripped.lower().startswith(b"content-length:"):
            use_content_length = True
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = inp.readline()
                if not hdr or hdr.strip() == b"":
                    break
            raw_payload = inp.read(length)
        else:
            raw_payload = stripped

        try:
            msg = json.loads(raw_payload.decode("utf-8"))
        except Exception:
            continue

        resp = handle_mcp_request(msg)
        if resp is None:
            continue
        resp_bytes = json.dumps(resp, ensure_ascii=False).encode("utf-8")
        if use_content_length:
            header = f"Content-Length: {len(resp_bytes)}\r\n\r\n".encode("ascii")
            out.write(header + resp_bytes)
        else:
            out.write(resp_bytes + b"\n")
        out.flush()


def run_self_test() -> None:
    """Validate MCP initialize, tools/list, and all 3 tools cleanly."""
    init_resp = handle_mcp_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp and init_resp["result"]["serverInfo"]["name"] == SERVER_NAME

    list_resp = handle_mcp_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    tools = [t["name"] for t in list_resp["result"]["tools"]]
    assert set(tools) == {
        "generate_vietqr_payment_url",
        "generate_freelance_invoice_html",
        "list_supported_vietnam_banks",
    }

    banks_resp = handle_mcp_request(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_supported_vietnam_banks", "arguments": {}}}
    )
    banks_data = json.loads(banks_resp["result"]["content"][0]["text"])
    assert banks_data["count"] >= 20

    qr_resp = handle_mcp_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "generate_vietqr_payment_url",
                "arguments": {
                    "bank_id": "VCB",
                    "account_no": "0123456789",
                    "amount_vnd": 484500,
                    "memo": "DEMO INVOICE",
                },
            },
        }
    )
    qr_data = json.loads(qr_resp["result"]["content"][0]["text"])
    assert "img.vietqr.io/image/VCB-0123456789-compact2.png" in qr_data["vietqr_image_url"]

    inv_resp = handle_mcp_request(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "generate_freelance_invoice_html",
                "arguments": {
                    "client_name": "Acme SaaS Ltd",
                    "items_json": json.dumps([{"description": "AI Workflow Audit", "qty": 1, "unit_price_usd": 49}]),
                    "bank_id": "VCB",
                    "account_no": "0123456789",
                },
            },
        }
    )
    inv_data = json.loads(inv_resp["result"]["content"][0]["text"])
    assert inv_data["total_vnd"] == 49 * 25500
    assert "<title>Invoice" in inv_data["html"]

    print("MCP_SELF_TEST_OK")


def build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="VietQR MCP Server & Python CLI Toolkit")
    parser.add_argument("--self-test", action="store_true", help="Run built-in MCP tool verification.")
    sub = parser.add_subparsers(dest="cli_cmd")

    sub.add_parser("banks", help="List supported Napas247 banks.")

    qr_p = sub.add_parser("qr", help="Generate a Napas247 VietQR payment URL.")
    qr_p.add_argument("--bank", required=True, help="Bank code (VCB, MB, TCB, ...)")
    qr_p.add_argument("--account", required=True, help="Bank account number")
    qr_p.add_argument("--amount", type=float, default=0, help="Amount in VND")
    qr_p.add_argument("--memo", default="", help="Transfer description")
    qr_p.add_argument("--name", default="", help="Account holder name")

    inv_p = sub.add_parser("invoice", help="Generate print-ready A4 HTML invoice with VietQR.")
    inv_p.add_argument("--client", required=True, help="Client name")
    inv_p.add_argument("--items", required=True, help="JSON list string of line items")
    inv_p.add_argument("--bank", default="VCB")
    inv_p.add_argument("--account", default="")
    inv_p.add_argument("--name", default="")
    inv_p.add_argument("--out", default="", help="Optional output .html path")
    return parser


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = build_cli_parser()
    args = parser.parse_args()

    if args.self_test:
        run_self_test()
        return

    if args.cli_cmd == "banks":
        print(json.dumps(list_supported_vietnam_banks(), ensure_ascii=False, indent=2))
        return

    if args.cli_cmd == "qr":
        res = generate_vietqr_payment_url(
            bank_id=args.bank,
            account_no=args.account,
            amount_vnd=args.amount,
            memo=args.memo,
            account_name=args.name,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.cli_cmd == "invoice":
        res = generate_freelance_invoice_html(
            client_name=args.client,
            items_json=args.items,
            bank_id=args.bank,
            account_no=args.account,
            account_name=args.name,
        )
        if args.out:
            Path(args.out).write_text(res["html"], encoding="utf-8")
            print(json.dumps({"saved_to": args.out, "invoice_no": res["invoice_no"], "total_vnd": res["total_vnd"]}, indent=2))
        else:
            print(res["html"])
        return

    serve_mcp_stdio()


if __name__ == "__main__":
    main()
