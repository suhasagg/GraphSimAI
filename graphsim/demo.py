from .models import Snapshot

def snapshot():
    data = [
        ('kafka','Kafka event backbone','queue',3200,0,.95),
        ('orders','Order service','service',1800,0,.9),
        ('payments','Payment service','service',2100,0,1),
        ('checkout','Checkout revenue workflow','workflow',900,18000,1),
        ('notifications','Notifications','service',400,0,.4),
        ('warehouse','Analytics warehouse','database',1200,0,.5),
        ('catalog','Product catalog','service',700,0,.6),
        ('region-a','Primary cloud region','region',0,0,.8),
        ('fulfillment','Fulfillment workflow','workflow',600,0,.8),
        ('carrier','External carrier','supplier',500,0,.5),
    ]
    edges = [('orders','kafka',.9),('payments','kafka',.7),('checkout','orders',.95),('checkout','payments',.98),('notifications','orders',.5),('warehouse','kafka',.6),('checkout','catalog',.4),('kafka','region-a',.9),('fulfillment','orders',.8),('fulfillment','carrier',.9)]
    return Snapshot(entities=[dict(id=i,name=n,kind=k,monthly_cost=c,revenue_per_hour=r,criticality=q,source=f'demo://inventory/{i}',description=f'{n} in sample commerce enterprise') for i,n,k,c,r,q in data], relations=[dict(source=a,target=b,kind='DEPENDS_ON',propagation=w,evidence=f'demo://dependency/{a}/{b}') for a,b,w in edges])
