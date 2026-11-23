"""Consulta canais pela Twitch Helix API oficial."""
import time, httpx
class TwitchMonitor:
    TOKEN="https://id.twitch.tv/oauth2/token"; STREAMS="https://api.twitch.tv/helix/streams"
    def __init__(self,channels,client_id,client_secret):
        self.channels=list(dict.fromkeys(n.lower() for n in channels)); self.client_id=client_id; self.secret=client_secret
        self.http=httpx.Client(timeout=20); self.access=None; self.expires=0
    def _token(self):
        if self.access and time.time()<self.expires-60: return self.access
        r=self.http.post(self.TOKEN,data={"client_id":self.client_id,"client_secret":self.secret,"grant_type":"client_credentials"}); r.raise_for_status()
        data=r.json(); self.access=data["access_token"]; self.expires=time.time()+int(data.get("expires_in",3600)); return self.access
    def check_live(self):
        params=[("user_login",n) for n in self.channels]; headers={"Client-Id":self.client_id,"Authorization":f"Bearer {self._token()}"}
        r=self.http.get(self.STREAMS,params=params,headers=headers)
        if r.status_code==401:
            self.access=None; headers["Authorization"]=f"Bearer {self._token()}"; r=self.http.get(self.STREAMS,params=params,headers=headers)
        r.raise_for_status(); live={x.get("user_login","").lower() for x in r.json().get("data",[])}
        return {n:n in live for n in self.channels}