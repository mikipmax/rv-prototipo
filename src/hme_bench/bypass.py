"""Evaluación estricta del bypass HME; solo banco."""
from dataclasses import dataclass
import math
CONDITIONS=("dry","wet","blocked"); FLOWS=(30,60)
def num(n,v,pos=False):
    if isinstance(v,bool) or not isinstance(v,(int,float)): raise TypeError(n)
    if not math.isfinite(float(v)) or (pos and v<=0) or (not pos and v<0): raise ValueError(n)
def text(n,v):
    if not isinstance(v,str) or not v.strip(): raise ValueError(n)
@dataclass(frozen=True)
class BypassProtocol:
    pressure_limits_pa: object; design_margin_pa: object; required_cycles: object; maximum_post_close_leak_lpm: float
    def validate(self):
        if dict(self.pressure_limits_pa)!={30:100.0,60:200.0}: raise ValueError("límites alterados")
        if dict(self.design_margin_pa)!={30:80.0,60:160.0}: raise ValueError("márgenes alterados")
        if dict(self.required_cycles)!={"dry":100,"wet":20,"blocked":20}: raise ValueError("conteos alterados")
        if self.maximum_post_close_leak_lpm!=0.5: raise ValueError("fuga alterada")
BASELINE_PROTOCOL=BypassProtocol({30:100.0,60:200.0},{30:80.0,60:160.0},{"dry":100,"wet":20,"blocked":20},0.5)
@dataclass(frozen=True)
class BypassObservation:
    configuration_id:str; coupon_lot:str; membrane_lot:str; membrane_material:str; membrane_thickness_mm:float; clamp_id:str; preload_n:float; condition:str; flow_lpm:int; cycle:int; opening_pressure_pa:float; system_pressure_after_open_pa:float; closing_pressure_pa:float; post_close_leak_lpm:float; stuck:bool; droplets:bool; particles:bool; calibration_valid:bool; leak_check_valid:bool; run_valid:bool; raw_sha256:str; evidence_sha256:str
    def __post_init__(self):
        for n in ("configuration_id","coupon_lot","membrane_lot","membrane_material","clamp_id","raw_sha256","evidence_sha256"): text(n,getattr(self,n))
        num("membrane_thickness_mm",self.membrane_thickness_mm,True); num("preload_n",self.preload_n)
        if self.condition not in CONDITIONS: raise ValueError("condition")
        if type(self.flow_lpm) is not int or self.flow_lpm not in FLOWS: raise ValueError("flow")
        if type(self.cycle) is not int or self.cycle<=0: raise ValueError("cycle")
        for n in ("opening_pressure_pa","system_pressure_after_open_pa","closing_pressure_pa","post_close_leak_lpm"): num(n,getattr(self,n))
        for n in ("stuck","droplets","particles","calibration_valid","leak_check_valid","run_valid"):
            if type(getattr(self,n)) is not bool: raise TypeError(n)
@dataclass(frozen=True)
class BypassResult:
    passed:bool; observations_evaluated:int; failures:tuple
def evaluate_configuration(rows,protocol=BASELINE_PROTOCOL):
    protocol.validate(); failures=[]; seen=set(); expected={(c,f,i) for f in FLOWS for c,n in protocol.required_cycles.items() for i in range(1,n+1)}
    if len({r.configuration_id for r in rows})>1: failures.append("campaña mezcla configuraciones")
    for r in rows:
        k=(r.condition,r.flow_lpm,r.cycle); ctx=f"{r.condition}/{r.flow_lpm}/ciclo {r.cycle}"
        if k in seen: failures.append(f"{ctx}: duplicado")
        seen.add(k)
        if k not in expected: failures.append(f"{ctx}: extra")
        lim=protocol.pressure_limits_pa[r.flow_lpm]
        checks=((not 0<=r.opening_pressure_pa<lim,"apertura"),(not 0<=r.system_pressure_after_open_pa<lim,"sistema tras abrir"),(not 0<=r.closing_pressure_pa<r.opening_pressure_pa,"cierre"),(not 0<=r.post_close_leak_lpm<=protocol.maximum_post_close_leak_lpm,"fuga"),(r.stuck,"atasco"),(r.droplets,"gotas"),(r.particles,"partículas"),(not r.calibration_valid,"calibración"),(not r.leak_check_valid,"prueba fugas"),(not r.run_valid,"corrida"))
        failures += [f"{ctx}: {label}" for bad,label in checks if bad]
    missing=expected-seen; extras=seen-expected
    if missing or extras or len(rows)!=len(expected): failures.append(f"cobertura exacta: faltantes {len(missing)}, extras {len(extras)}")
    return BypassResult(not failures,len(rows),tuple(failures))
