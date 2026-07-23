import json
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from pymodbus.client import ModbusTcpClient

try:
    from hermes_logging import setup_logging
except Exception:  # standalone fallback
    def setup_logging(*args, **kwargs):
        logging.basicConfig()

BASE_OUTPUT = Path(__file__).with_name("AD4961 Data")
DAILY_STATE_FILE = BASE_OUTPUT / "daily_baseline.json"

REQUIRED_KEYS = [
    "ip",
    "port",
    "device_id",
    "poll_seconds",
    "shift_start",
    "shift_end",
    "export_dir",
    "REG_TOTAL",
    "REG_OVER",
    "REG_UNDER",
    "REG_WEIGHT",
]

    # "REG_TOTAL": 44,
    # "REG_OVER": 30049-3001, #30049
    # "REG_UNDER": 50,
    # "REG_WEIGHT": 60,

#subtract 3001 to get the value
DEFAULT_CONFIG = {
    "ip": os.environ.get("AD4961_IP", "192.168.0.1"),
    "port": int(os.environ.get("AD4961_PORT", 502)),
    "device_id": int(os.environ.get("AD4961_DEVICE_ID", 1)),
    "poll_seconds": float(os.environ.get("AD4961_POLL", 1)),
    "shift_start": "07:00",
    "shift_end": "15:30",
    "export_dir": os.environ.get("AD4961_EXPORT", str(BASE_OUTPUT)),
    "REG_TOTAL": 44,
    "REG_OVER": 49, #30049
    "REG_UNDER": 92,
    "REG_WEIGHT": 128,
    "recipe_name": "",
    "over_threshold": None,
    "under_threshold": None,
    "smtp_server": "",
    "smtp_port": "465",
    "smtp_user": "",
    "smtp_password": "",
    "alert_email": "",
}

log = logging.getLogger("ad4961")

def load_daily_baseline():
    if DAILY_STATE_FILE.exists():
        try:
            with DAILY_STATE_FILE.open("r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass

    return {
        "date": "",
        "start_total": None,
        "start_over": None,
        "start_under": None
    }


def save_daily_baseline(date, total, over, under):
    DAILY_STATE_FILE.write_text(
        json.dumps({
            "date": date,
            "start_total": total,
            "start_over": over,
            "start_under": under
        }, indent=4),
        encoding="utf-8"
    )


def load_config():
    path = Path(__file__).with_name("ad4961_config.json")
    cfg = dict(DEFAULT_CONFIG)
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                cfg.update({k: data[k] for k in data if k in cfg})
        except Exception as exc:
            log.warning("Config load failed: %s", exc)
    missing = [k for k in REQUIRED_KEYS if k not in cfg or cfg[k] in (None, "")]
    if missing:
        raise RuntimeError(f"Missing config keys: {', '.join(missing)}")
    return cfg


def ensure_dirs(export_dir: Path):
    export_dir.mkdir(parents=True, exist_ok=True)
    BASE_OUTPUT.mkdir(parents=True, exist_ok=True)


def connect(cfg):
    try:
        client = ModbusTcpClient(
            host=cfg["ip"],
            port=int(cfg["port"]),
            timeout=3,
        )
        client.connect()
        return client
    except Exception as exc:
        log.warning("Modbus connect failed: %s", exc)
        return None


def read_reg(client, cfg, name):
    address = int(cfg[name])
    try:
        rr = client.read_input_registers(address=address, count=2, device_id=int(cfg["device_id"]))
    except Exception:
        return None
    regs = list(getattr(rr, "registers", []) or [])
    if len(regs) < 2:
        return None
    return regs[0] + (regs[1] << 16)

def read_reg_print(client, cfg, name):
    address = int(cfg[name])
    try:
        rr = client.read_input_registers(address=address, count=2, device_id=int(cfg["device_id"]))
        if rr is None or getattr(rr, "isError", lambda: False)():
            print('READ', name, 'addr', address, 'ERR', repr(rr))
            return None
        regs = list(getattr(rr, "registers", []) or [])
        if len(regs) < 2:
            print('READ', name, 'addr', address, 'SHORT', regs)
            return None
        
        value = regs[0] + (regs[1] << 16)

        print('READ', name, 'addr', address, 'VALUE', value, 'regs', regs)
        return value
    except Exception as exc:
        print('READ', name, 'addr', address, 'EXC', repr(exc))
        return None


def check_shift(shift_start, shift_end):
    now = datetime.now()
    current = now.strftime("%H:%M")
    try:
        start = datetime.strptime(shift_start, "%H:%M").time()
        end = datetime.strptime(shift_end, "%H:%M").time()
    except ValueError:
        return True
    current_t = datetime.strptime(current, "%H:%M").time()
    if start <= end:
        return start <= current_t <= end
    return current_t >= start or current_t <= end


def send_email_alert(cfg, subject, body):
    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        msg = MIMEMultipart()
        msg["From"] = cfg.get("smtp_user", "")
        msg["To"] = cfg.get("alert_email", "")
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "html"))
        with smtplib.SMTP_SSL(
            cfg.get("smtp_server", ""), int(cfg.get("smtp_port", "465") or 465)
        ) as server:
            server.login(cfg.get("smtp_user", ""), cfg.get("smtp_password", ""))
            server.sendmail(cfg.get("smtp_user", ""), cfg.get("alert_email", ""), msg.as_string())
        log.info("Alert email sent: %s", subject)
    except Exception as exc:
        log.warning("Alert email failed: %s", exc)


def run():
    cfg = load_config()
    ensure_dirs(Path(cfg["export_dir"]))
    ensure_dirs(BASE_OUTPUT)
    setup_logging()

    client = connect(cfg)
    if client is None:
        print("Unable to connect. Check IP/port/device ID.")
        return

    weights = []
    totals = []
    overs = []
    unders = []
    times = []
    start_time = time.time()

    figs = {}
    lines = {}
    axes = {}
    weight_min = None
    weight_max = None

    def set_weight_ylim(ax, current):
        nonlocal weight_min, weight_max
        vals = [v for v in weights[-60:] if v is not None]
        if not vals:
            vals = [current] if current is not None else [0]
        weight_min = min(vals)
        weight_max = max(vals)
        pad = max(5.0, (weight_max - weight_min) * 0.25)
        low = max(0.0, weight_min - pad)
        high = weight_max + pad
        ax.set_ylim(low, high)
    for key, title, color in [
        ("weight", "weight reading", None),
        ("over", "overweight", "red"),
        ("under", "underweight", "orange"),
    ]:
        fig, ax = plt.subplots(figsize=(12, 5))
        line, = ax.plot([], [], label=title, color=color)
        ax.set_title(title)
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Count")
        ax.grid(True)
        ax.legend(loc="upper left")
        figs[key] = fig
        lines[key] = line
        axes[key] = ax

    rows = []
    shift_over_rejects = 0
    shift_under_rejects = 0
    shift_total_rejects = 0
    plot_over_rejects = 0
    plot_under_rejects = 0
    last_raw_over = 0
    last_raw_under = 0
    last_total = 0
    daily_state = load_daily_baseline()
    today = datetime.now().strftime("%Y-%m-%d")
    machine_start_value = daily_state.get("start_total")
    over_start_value = daily_state.get("start_over")
    under_start_value = daily_state.get("start_under")

    if daily_state.get("date") != today:
        machine_start_value = None
        over_start_value = None
        under_start_value = None


    daily_total = 0
    shift_over_rejects = 0
    shift_under_rejects = 0
    last_weight_kg = 0.0
    plot_counter = 0
    comm_ok = True
    last_comm_test = 0

    shift_hour, shift_minute = map(int, cfg["shift_start"].split(":"))

    last_shift_reset = datetime.now().replace(
        hour=shift_hour,
        minute=shift_minute,
        second=0,
        microsecond=0
    )

    if datetime.now() >= last_shift_reset:
        last_shift_reset += timedelta(days=1)
    alert_sent = {
        "over": False,
        "under": False,
        "connection": False,
    }

    try:
        daily_total = 0
        while True:
            # heartbeat every 15 minutes
            now_ts = time.time()
            if now_ts - last_comm_test >= 900:
                last_comm_test = now_ts
                try:
                    read_reg_print(client, cfg, "REG_WEIGHT")
                    comm_ok = True
                except Exception:
                    comm_ok = False

            in_shift = check_shift(cfg.get("shift_start", "07:00"), cfg.get("shift_end", "15:30"))
            weight = read_reg_print(client, cfg, "REG_WEIGHT")
            machine_total = read_reg_print(client, cfg, "REG_TOTAL")
            over = read_reg_print(client, cfg, "REG_OVER")
            under = read_reg_print(client, cfg, "REG_UNDER")

            if machine_total is not None:

                today = datetime.now().strftime("%Y-%m-%d")

                # First reading of the day
                if (
                    machine_start_value is None
                    or over_start_value is None
                    or under_start_value is None
                ):

                    machine_start_value = machine_total
                    over_start_value = over
                    under_start_value = under

                    save_daily_baseline(
                        today,
                        machine_start_value,
                        over_start_value,
                        under_start_value
                    )

                    print(
                        f"NEW DAILY BASELINE STORED:"
                        f" TOTAL={machine_start_value}"
                        f" OVER={over_start_value}"
                        f" UNDER={under_start_value}"
                    )


                if machine_start_value is not None:
                    daily_total = machine_total - machine_start_value
                else:
                    daily_total = 0

                if over_start_value is not None:
                    daily_over_rejects = over - over_start_value
                else:
                    daily_over_rejects = 0

                if under_start_value is not None:
                    daily_under_rejects = under - under_start_value
                else:
                    daily_under_rejects = 0

                print(
                    f"DEBUG TOTAL -> Machine:{machine_total} | "
                    f"Start:{machine_start_value} | "
                    f"Daily:{daily_total}"
                )
            
            reg_map_path = Path(tempfile.gettempdir()) / "ad4961_reg_map.json"
            try:
                reg_map_path.write_text(json.dumps({
                    "REG_TOTAL": cfg["REG_TOTAL"],
                    "REG_OVER": cfg["REG_OVER"],
                    "REG_UNDER": cfg["REG_UNDER"],
                    "REG_WEIGHT": cfg["REG_WEIGHT"],
                    "last_total": daily_total,
                    "last_over": over,
                    "last_under": under,
                    "last_weight": weight,
                }, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass

            if weight is None or machine_total is None or over is None or under is None:
                comm_ok = False
                time.sleep(max(0.1, float(cfg.get("poll_seconds", 1))))
                continue
            comm_ok = True

            weight_kg = weight / 1000.0
            current_time = time.time() - start_time

            shift_over_rejects = daily_over_rejects
            shift_under_rejects = daily_under_rejects
            shift_total_rejects = (
                daily_over_rejects +
                daily_under_rejects
            )

            shift_total_rejects = (
                shift_over_rejects +
                shift_under_rejects
            )


            times.append(current_time)
            weights.append(weight_kg)
            totals.append(daily_total)
            overs.append(plot_over_rejects)
            unders.append(plot_under_rejects)

            plot_counter += 1
            if plot_counter % 10 == 0:
                for key, data in [("weight", weights), ("over", overs), ("under", unders)]:
                    lines[key].set_data(times, data)
                    axes[key].set_xlim(max(0, current_time - 120), max(120, current_time))
                    if key == "weight":
                        set_weight_ylim(axes[key], weights[-1] if weights else None)
                    else:
                        axes[key].set_ylim(0, max(1, max(data or [0])))
                    figs[key].canvas.draw()


            if True:
                try:
                    figs["weight"].savefig(BASE_OUTPUT / "weight_reading.png", bbox_inches="tight")
                    figs["over"].savefig(BASE_OUTPUT / "rejects_count.png", bbox_inches="tight")
                    figs["under"].savefig(BASE_OUTPUT / "under_weight.png", bbox_inches="tight")
                    pd.DataFrame(rows).to_csv(Path(cfg["export_dir"]) / "report.csv", index=False)
                    (Path(cfg["export_dir"]) / "state.json").write_text(
                        json.dumps(
                            {
                                "weight_kg": round(float(weight_kg), 3),
                                "total": int(daily_total),
                                "over_rejects": int(daily_over_rejects),
                                "under_rejects": int(daily_under_rejects),
                                "over_rejects_count": int(plot_over_rejects),
                                "under_rejects_count": int(plot_under_rejects),
                                "shift_over_rejects": int(shift_over_rejects),
                                "shift_under_rejects": int(shift_under_rejects),
                                "shift_total_rejects": int(shift_total_rejects),
                                "in_shift": bool(in_shift),
                                "comm_ok": bool(comm_ok),
                                "updated_at": datetime.now().isoformat(timespec="seconds"),
                            },
                            ensure_ascii=False,
                        ),
                        encoding="utf-8",
                    )
                    try:
                        (Path(__file__).parent / "report.csv").write_text(
                            (Path(cfg["export_dir"]) / "report.csv").read_text(encoding="utf-8"), encoding="utf-8"
                        )
                        (Path(__file__).parent / "state.json").write_text(
                            (Path(cfg["export_dir"]) / "state.json").read_text(encoding="utf-8"), encoding="utf-8"
                        )
                    except Exception:
                        pass
                except Exception as exc:
                    print("Dashboard export failed:", exc)

            row = {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "recipe": cfg.get("recipe_name", ""),
                "weight_kg": round(float(weight_kg), 3),
                "total": int(daily_total),
                "over_rejects": int(daily_over_rejects),
                "under_rejects": int(daily_under_rejects),
                "in_shift": bool(in_shift),
                "shift_over_rejects": int(shift_over_rejects),
                "shift_under_rejects": int(shift_under_rejects),
                "shift_total_rejects": int(shift_total_rejects),
            }
            rows.append(row)
            log.info(
                "t=%s weight=%s total=%s over=%s under=%s",
                row["timestamp"],
                row["weight_kg"],
                row["over_rejects"],
                row["under_rejects"],
            )

            if cfg.get("over_threshold") is not None and int(over) > int(cfg["over_threshold"]) and not alert_sent["over"]:
                send_email_alert(cfg, "AD-4961 Over-Reject Alert", f"Over rejects={over}")
                alert_sent["over"] = True
            if cfg.get("under_threshold") is not None and int(under) > int(cfg["under_threshold"]) and not alert_sent["under"]:
                send_email_alert(cfg, "AD-4961 Under-Reject Alert", f"Under rejects={under}")
                alert_sent["under"] = True

            shift_total_rejects = shift_over_rejects + shift_under_rejects
            if datetime.now() >= last_shift_reset:
                try:
                    run_date = datetime.now().strftime("%B %d %Y")
                    report_name = f"AD4961_{run_date} check weigher report.csv"
                    out_report = Path(cfg["export_dir"]) / report_name
                    if rows:
                        pd.DataFrame(rows).to_csv(out_report, index=False)
                        print(f"Saved report: {out_report}")
                except Exception as exc:
                    print("Report export failed:", exc)

                rows.clear()
                # Reset graphs
                plot_over_rejects = 0
                plot_under_rejects = 0

                # IMPORTANT:
                # Capture current machine counters as the new baseline
                machine_start_value = machine_total
                over_start_value = over
                under_start_value = under

                # Save new baseline to disk
                save_daily_baseline(
                    datetime.now().strftime("%Y-%m-%d"),
                    machine_start_value,
                    over_start_value,
                    under_start_value
                )


                # Reset displayed counters
                daily_total = 0
                daily_over_rejects = 0
                daily_under_rejects = 0

                shift_over_rejects = 0
                shift_under_rejects = 0
                shift_total_rejects = 0

                last_shift_reset += timedelta(days=1)
                
                alert_sent["over"] = False
                alert_sent["under"] = False
                log.info("Shift reset at %s", datetime.now().isoformat(timespec="seconds"))

            print(
                f"Weight: {weight_kg:.3f} | Total: {daily_total} | Over: {over} | Under: {under} | Shift Total Rejects: {shift_total_rejects} | Plot Over: {plot_over_rejects} | Plot Under: {plot_under_rejects} | Shift: {'ON' if in_shift else 'OFF'}"
            )
            time.sleep(max(0.1, float(cfg.get("poll_seconds", 1))))
    except KeyboardInterrupt:
        pass
    finally:
        try:
            client.close()
        except Exception:
            pass
        if rows:
            today = datetime.now().strftime("%Y-%m-%d")
            out = Path(cfg["export_dir"]) / f"AD4961_{today}.csv"
            pd.DataFrame(rows).to_csv(out, index=False)
            print(f"Saved CSV: {out}")
        print("Stopped.")


if __name__ == "__main__":
    run()
