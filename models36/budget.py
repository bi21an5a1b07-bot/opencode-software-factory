# Budget for one typical factory request (3 tasks). Prices: example tier prices, USD per 1M tokens.
P={'nova-micro':(0.035,0.14),'nova-lite':(0.06,0.24),'gpt-oss-20b':(0.07,0.30),'gpt-oss-120b':(0.15,0.60),
'nemotron-super-120b':(0.15,0.65),'gpt-5.6-luna':(0.26,1.58),'nova-pro':(0.80,3.20),'gemini-3.7-flash':(0.75,3.75),
'gemini-3.8-flash':(0.75,3.75),'gemini-4-hydrogen':(1.50,7.50),'gemini-3.5-flash':(1.50,9.00),
'gemini-3.1-pro-preview':(2.00,12.00),'gemini-4-neon':(3.00,15.00),'gpt-5.6-terra':(2.64,15.84),'gpt-5.4':(3.30,19.80),
'gemini-4-argon':(4.00,20.00),'gemini-4-carbon':(4.00,20.00)}
# agent: (input tokens, output tokens) per request. Input counts every re-read of the context in the agent loop.
T={'orchestrator':(1_200_000,40_000),   # grill + plan review + ~40 turns at ~30k context
   'planner':(240_000,30_000),          # plan + 1 fix plan: 2 runs x 8 turns x 15k
   'builder':(2_000_000,80_000),        # 5 runs (3 tasks, 1 rework, 1 review fix) x 20 turns x 20k
   'builder-strong':(300_000,15_000),   # 0.5 escalation run on average x 20 turns x 30k
   'verifier':(1_800_000,50_000),       # 6 runs (incl. 1 repro) x 12 turns x 25k
   'reviewer':(600_000,20_000),         # 6 verifications x 2 axes x 5 turns x 10k
   'review-rules':(400_000,8_000),      # 2 agents x 2 rounds x 5 turns x 20k
   'review-bugs':(320_000,8_000),       # 2 rounds x 8 turns x 20k
   'review-history':(240_000,6_000),    # 2 rounds x 6 turns x 20k
   'review-score':(80_000,4_000),       # 2 rounds x 4 turns x 10k
   'title':(6_000,300)}
MAIN={'orchestrator':'gemini-4-hydrogen','planner':'gemini-4-carbon','builder':'gemini-4-hydrogen','builder-strong':'gemini-4-carbon',
 'verifier':'gpt-5.6-terra','reviewer':'gpt-5.6-luna','review-rules':'gpt-5.6-luna','review-bugs':'gpt-5.6-terra',
 'review-history':'nemotron-super-120b','review-score':'gpt-oss-120b','title':'nova-micro'}
FALL={'orchestrator':'gemini-3.8-flash','planner':'gemini-4-hydrogen','builder':'gemini-3.8-flash','builder-strong':'gemini-4-hydrogen',
 'verifier':'gpt-5.6-terra','reviewer':'gpt-5.6-luna','review-rules':'gpt-oss-120b','review-bugs':'gpt-5.6-luna',
 'review-history':'nemotron-super-120b','review-score':'gpt-oss-20b','title':'nova-micro'}
def cost(S,show=False):
    tot=0
    for a,(i,o) in T.items():
        pi,po=P[S[a]]; c=i/1e6*pi+o/1e6*po; tot+=c
        if show: print(f'  {a:15s} {S[a]:22s} in {i/1e6:5.2f}M out {o/1e3:5.0f}k  ${c:6.2f}')
    return tot
if __name__=='__main__':
    for n,S in (('main',MAIN),('fallback',FALL)):
        print(n); c=cost(S,True); print(f'  TOTAL ${c:.2f} per request; {int(50//c)} requests per $50 day')
    print('input total %.2fM output total %.0fk'%(sum(i for i,o in T.values())/1e6,sum(o for i,o in T.values())/1e3))
