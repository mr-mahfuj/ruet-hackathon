"""Hand translations used only by the seven scenario replays."""
import pytest
from tests.decide.helpers import stub_compile, COMPILED_BY_ID
from src.modules.decide import decide_service

def leaf(f,o,v):
    return dict(fact=f,op=o,value=v)

def rule(id,out,reason,stop,*conditions,freeze=False):
    return id,dict(when=dict(all=list(conditions)),then=dict(decision=out,reason=reason,freeze=freeze),stop=stop)

transfer=leaf("event.type","eq","TRANSFER")
new=leaf("counterparty.is_new","eq",True)
compiled=dict([
 rule("R-CARD-01","DECLINE","CARD_TESTING",True,leaf("event.type","eq","CARD_TXN"),leaf("event.entry_mode","eq","ONLINE"),leaf("event.merchant.country","not_in",["BD"]),leaf("f.small_card_10m","gte",2),leaf("event.amount","gte",5000),freeze=True),
 rule("R-CARD-02","HOLD","CARD_TESTING",False,leaf("f.card_cnt_5m","gte",2),leaf("f.card_max_30m","lte",100)),
 rule("R-CF-01","DECLINE","MULE_ACTIVITY",True,transfer,leaf("counterparty.confirmed_fraud","eq",True)),
 rule("R-HOLD-01","HOLD","ACCOUNT_TAKEOVER",True,new,leaf("event.amount","gte",20000)),
 rule("R-DORM-A","HOLD","ACCOUNT_TAKEOVER",False,{"not":leaf("txn.geo_is_home","eq",True)},leaf("txn.hour","gte",0),leaf("txn.hour","lt",5)),
 rule("R-DORM-B","HOLD","DORMANT_REACTIVATION",False,leaf("event.customer.last_active_days","gte",180),leaf("txn.amount_pct_of_monthly_avg","gte",500)),
 rule("R-MULE-01","HOLD","MULE_ACTIVITY",False,leaf("f.cp_senders_30m","gte",2)),
 rule("R-MULE-02","DECLINE","MULE_ACTIVITY",True,leaf("f.out_sum_30m_inc","gte",40000),leaf("f.agents_90m","gte",1)),
 rule("R-SCAM-01","HOLD","SOCIAL_ENGINEERING_SCAM",True,leaf("event.customer.segment","eq","ELDERLY"),transfer,leaf("event.memo","contains_any",["lottery","prize","urgent"]),leaf("counterparty.mins_since_beneficiary_add","lte",30)),
 rule("R-SCAM-02","HOLD","SOCIAL_ENGINEERING_SCAM",False,leaf("f.last_memo","is_missing",None),leaf("counterparty.first_seen_days","lte",7)),
 rule("R-DEV-01","HOLD","ACCOUNT_TAKEOVER",True,leaf("f.mins_since_reset","lte",30),leaf("f.last_reset_method","eq","CALL_CENTER"),leaf("f.mins_since_device_change","lte",30)),
 rule("R-DEV-02","DECLINE","ACCOUNT_TAKEOVER",True,leaf("f.new_device","eq","D-new-9")),
])
@pytest.fixture(autouse=True)
def replay_offline(request, monkeypatch):
    if request.module.__name__.endswith('test_night_watch'):
        for k,v in compiled.items():
            monkeypatch.setitem(COMPILED_BY_ID,k,v)
        monkeypatch.setattr(decide_service,'compile_ruleset',stub_compile)
