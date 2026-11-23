"""Monitor lives via APIs oficiais; não simula audiência nem resgata pontos."""
import json, logging, os, time, webbrowser
from pathlib import Path
from dotenv import load_dotenv
from twitch_miner import TwitchMonitor
from kick_miner import KickMonitor
ROOT=Path(__file__).resolve().parent

def main():
    load_dotenv(ROOT/".env")
    path=ROOT/"config.json"
    if not path.exists(): raise SystemExit("Copie config.example.json para config.json e configure os canais.")
    cfg=json.loads(path.read_text(encoding="utf-8")); chans={"twitch":[],"kick":[]}
    for item in cfg.get("channels",[]):
        p=str(item.get("platform","")).lower(); c=str(item.get("channel","")).strip().lstrip("@")
        if p not in chans or not c: raise SystemExit(f"Canal inválido: {item!r}")
        chans[p].append(c)
    if not any(chans.values()): raise SystemExit("Configure ao menos um canal.")
    monitors={}
    for p, cls in (("twitch",TwitchMonitor),("kick",KickMonitor)):
        if chans[p]:
            cid=os.getenv(p.upper()+"_CLIENT_ID","").strip(); secret=os.getenv(p.upper()+"_CLIENT_SECRET","").strip()
            if not cid or not secret: raise SystemExit(f"Defina {p.upper()}_CLIENT_ID e {p.upper()}_CLIENT_SECRET no .env.")
            monitors[p]=cls(chans[p],cid,secret)
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s",datefmt="%H:%M:%S")
    interval=max(30,int(cfg.get("poll_interval_seconds",60))); previous={}; failures=0
    logging.info("Monitor iniciado. Ctrl+C encerra.")
    try:
        while True:
            ok=True
            for p, monitor in monitors.items():
                try:
                    for c, live in monitor.check_live().items():
                        k=f"{p}:{c.lower()}"; logging.info("%s — %s: %s",p,c,"AO VIVO" if live else "offline")
                        if live and not previous.get(k,False):
                            url=f"https://www.twitch.tv/{c}" if p=="twitch" else f"https://kick.com/{c}"
                            logging.info("Live começou: %s",url)
                            if cfg.get("open_browser_on_live",False): webbrowser.open(url)
                        previous[k]=live
                except Exception as exc: ok=False; logging.error("Falha consultando %s: %s",p,exc)
            if ok: failures=0; delay=interval
            else:
                failures+=1; delay=min(interval*2**min(failures,5),900); logging.info("Nova tentativa em %ss (backoff).",delay)
            time.sleep(delay)
    except KeyboardInterrupt: logging.info("Monitor encerrado.")
if __name__=="__main__": main()