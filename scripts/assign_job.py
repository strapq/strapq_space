import asyncio
from motor.motor_asyncio import AsyncIOMotorClient

async def fix_order():
    client = AsyncIOMotorClient('mongodb://localhost:27017')
    db = client['test_database']
    
    user = await db.users.find_one({'email': 'test@strapq.com'}, {'_id': 0, 'id': 1})
    print(f'User: {user}')
    
    if not user:
        print('User not found')
        client.close()
        return
    
    assets = await db.assets.find({'owner_id': user['id']}, {'_id': 0, 'id': 1, 'name': 1}).to_list(10)
    print(f'Assets: {assets}')
    
    if assets:
        asset_id = assets[0]['id']
        order = await db.orders.find_one({'status': {'$in': ['pending', 'matched']}}, {'_id': 0, 'id': 1, 'tracking_code': 1})
        if order:
            print(f'Assigning order {order["id"]} ({order.get("tracking_code")}) to asset {asset_id}')
            await db.orders.update_one({'id': order['id']}, {'$set': {'assigned_assets': [asset_id], 'status': 'matched'}})
            print('Done!')
        else:
            print('No pending orders found')
    else:
        print('No assets found')
    
    client.close()

asyncio.run(fix_order())
