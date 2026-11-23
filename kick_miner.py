"""Consulta canais pela Developer Public API oficial da Kick."""
import time, httpx
class KickMonitor:
    TOKEN="https://id.kick.com/oauth/token"; API="https://api.kick.com/public/v1"
    def __init__(self,channels,client_id,client_secret):
        self.channels=list(dict.fromkeys(n.lower() for n in channels)); self.client_id=client_id; self.secret=client_secret
        self.http=httpx.Client(timeout=20); self.access=None; self.expires=0; self.ids={}
    def _token(self):
        if self.access and time.time()<self.expires-60: return self.access
        r=self.http.post(self.TOKEN,data={"client_id":self.client_id,"client_secret":self.secret,"grant_type":"client_credentials"}); r.raise_for_status()
        data=r.json(); self.access=data["access_token"]; self.expires=time.time()+int(data.get("expires_in",3600)); self.ids.clear(); return self.access
    def _get(self,path,params):
        for attempt in range(2):
            r=self.http.get(self.API+path,params=params,headers={"Authorization":f"Bearer {self._token()}"})
            if r.status_code==401 and attempt==0: self.access=None; continue
            r.raise_for_status(); return r.json()
        raise RuntimeError("Falha de autenticação na Kick.")
    def check_live(self):
        missing=[n for n in self.channels if n not in self.ids]
        for i in range(0,len(missing),50):
            batch=missing[i:i+50]; data=self._get("/channels",[("slug",n) for n in batch]).get("data",[])
            for row in data:
                slug=str(row.get("slug","")).lower(); uid=row.get("broadcaster_user_id",row.get("user_id"))
                if slug in batch and uid is not None: self.ids[slug]=int(uid)
        result={n:False for n in self.channels}; known=[n for n in self.channels if n in self.ids]
        for i in range(0,len(known),100):
            batch=known[i:i+100]; params=[("user_id",str(self.ids[n])) for n in batch]
            data=self._get("/users/livestreams",params).get("data",[])
            live={int(x.get("broadcaster_user_id",x.get("user_id",(x.get("broadcaster_user") or {}).get("id",-1)))) for x in data}
            for n in batch: result[n]=self.ids[n] in live
        return result