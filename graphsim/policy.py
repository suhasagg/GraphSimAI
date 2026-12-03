"""Fail-closed scenario review policy. Approval never executes cloud actions."""
import os

def check(state):
    risk=state['risk']; finance=state['financial']; reasons=[]
    loss_limit=float(os.getenv('MAX_REVENUE_LOSS_USD','100000'))
    if not state['evaluation']['passed']: reasons.append('Evaluation failed')
    if finance['estimated_revenue_loss']>loss_limit: reasons.append('Revenue loss exceeds policy limit')
    if finance['projected_monthly_cost']<0: reasons.append('Invalid projected cost')
    if any(c['operation']=='outage' for c in state['scenario']['changes']) and risk['level']=='critical': reasons.append('Critical outage cannot be queued')
    return {'allowed':not reasons,'reasons':reasons,'requires_independent_approval':True,'external_execution':False,'loss_limit_usd':loss_limit}
