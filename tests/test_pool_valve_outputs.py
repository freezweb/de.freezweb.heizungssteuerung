from types import SimpleNamespace
import pytest
from heizung.__main__ import _pool_valve_outputs, _write_outputs
from heizung.lib.config import ChannelConfig, IoMap
from heizung.lib.hand_auto import HandAutoManager
from heizung.lib.iohw import HardwareSnapshot, SimulatedIO
from heizung.lib.pool_valve import PoolValveController
from heizung.lib.state import StateStore


def setup(tmp_path):
    io=IoMap(revpi={},ai={},
        do={i:ChannelConfig(i,'do',i,c) for i,c in [('DO02','pumpe_bw_lade'),('DO12','sv_pool_auf'),('DO13','sv_pool_zu'),('DO19','pumpe_pool'),('DO23','pumpe_wp1')]},
        ao={'AO08':ChannelConfig('AO08','ao','AO08','sv_pool_pct')},
        di={'DI12':ChannelConfig('DI12','di','I_12','oelbrenner_wasserdruck_stoerung')},
        rtd={'RTD03':ChannelConfig('RTD03','rtd','RTD_3','bw_oben')})
    config=SimpleNamespace(io_map=io,setting=lambda name,default=None: True if name=='pool.ventil_automatik' else default)
    hand=HandAutoManager(io,StateStore(tmp_path/'hand.json'),default_timeout_min=None)
    storage=SimpleNamespace(enabled=True,allowed=True,storage_target_c=45.)
    mqtt=SimpleNamespace(base='heizung',publish_json=lambda *a,**kw:None)
    return config,hand,storage,mqtt


@pytest.mark.asyncio
async def test_physical_channels_and_manual_interlock(tmp_path):
    cfg,hand,storage,mqtt=setup(tmp_path)
    hand.set_hand('DO02',True,now_ts=100)
    hand.set_hand('DO12',True,now_ts=100)
    hand.set_hand('DO13',True,now_ts=100)
    io=SimulatedIO(cfg.io_map);controller=PoolValveController()
    snap=HardwareSnapshot(di={'DI12':True},rtd={'RTD03':25},do={'DO12':False,'DO13':False})
    ao={};auto={'DO02':True,'DO19':True,'DO23':True}
    override=_pool_valve_outputs(cfg,controller,hand,snap,auto,ao,storage,SimpleNamespace(active=False),100,0,mqtt)
    do,applied_ao=await _write_outputs(cfg,cfg.io_map,io,hand,auto,ao,snap,100,pool_output_override=override)
    assert not do['DO02'] and not do['DO12'] and do['DO13'] and not do['DO19']
    assert do['DO23'] is True
    assert io.ao_values['AO08']==0 and applied_ao['AO08']==0


@pytest.mark.parametrize('pressure',[False,None])
def test_missing_or_bad_pressure_overrides_manual_pump(tmp_path,pressure):
    cfg,hand,storage,mqtt=setup(tmp_path)
    hand.set_hand('DO02',True,now_ts=100)
    controller=PoolValveController();controller.position=50;controller.target=50
    snap=HardwareSnapshot(di={'DI12':pressure},rtd={'RTD03':25},do={'DO12':False,'DO13':False})
    output=_pool_valve_outputs(cfg,controller,hand,snap,{'DO02':True},{},storage,SimpleNamespace(active=False),100,0,mqtt)
    assert not output['DO02'] and not output['DO12']


def test_uses_wt_outlet_not_pool_vl_sensor(tmp_path):
    cfg,hand,storage,mqtt=setup(tmp_path)
    controller=PoolValveController();controller.position=50;controller.target=50
    snap=HardwareSnapshot(di={'DI12':True},rtd={'RTD03':47},do={'DO12':False,'DO13':False})
    output=_pool_valve_outputs(cfg,controller,hand,snap,{'DO02':True},{},storage,SimpleNamespace(active=False),100,0,mqtt)
    assert not output['DO02'] and not output['DO12']
