from datetime import datetime, timezone
from uuid import UUID
from fastapi import HTTPException, Request


def install(app, sb, verify, require_admin):
    def booking_id(value):
        try:
            return str(UUID(value))
        except ValueError:
            raise HTTPException(400, 'Некорректная запись.')

    async def get_booking(value):
        rows = (await sb('GET', '/rest/v1/nail_bookings', params={'id':'eq.'+booking_id(value), 'select':'id,telegram_id,client_name,service_name,status,starts_at,ends_at'})).json()
        if not rows:
            raise HTTPException(404, 'Запись не найдена.')
        return rows[0]

    def finished(b):
        try:
            end = datetime.fromisoformat(b['ends_at'].replace('Z','+00:00'))
            return b['status'] == 'confirmed' and end <= datetime.now(timezone.utc)
        except (KeyError, TypeError, ValueError):
            return False

    @app.get('/api/reviews')
    async def reviews():
        return (await sb('GET','/rest/v1/nail_reviews',params={'select':'id,client_name,rating,body,created_at','order':'created_at.desc','limit':'100'})).json()

    @app.get('/api/reviews/mine')
    async def mine(request: Request):
        user = verify(request.headers.get('X-Telegram-Init-Data',''))
        attendance = (await sb('GET','/rest/v1/nail_review_visits',params={'telegram_id':'eq.'+str(user['id']),'select':'booking_id'})).json()
        previous = (await sb('GET','/rest/v1/nail_reviews',params={'telegram_id':'eq.'+str(user['id']),'select':'booking_id'})).json()
        return {'eligible':[r['booking_id'] for r in attendance], 'reviewed':[r['booking_id'] for r in previous]}

    @app.post('/api/reviews')
    async def create(request: Request):
        user = verify(request.headers.get('X-Telegram-Init-Data',''))
        body = await request.json()
        bid = booking_id(str(body.get('booking_id','')))
        b = await get_booking(bid)
        if b['telegram_id'] != user['id'] or not finished(b):
            raise HTTPException(403, 'Отзыв доступен после подтверждённого визита.')
        eligible=(await sb('GET','/rest/v1/nail_review_visits',params={'booking_id':'eq.'+bid,'telegram_id':'eq.'+str(user['id']),'select':'booking_id'})).json()
        if not eligible:
            raise HTTPException(403, 'Мастер ещё не подтвердил визит.')
        text=str(body.get('text') or '').strip()
        rating=body.get('rating')
        if type(rating) is not int or not 1<=rating<=5 or not 1<=len(text)<=1000:
            raise HTTPException(400, 'Поставь оценку и напиши отзыв до 1000 символов.')
        existing=(await sb('GET','/rest/v1/nail_reviews',params={'booking_id':'eq.'+bid,'select':'id'})).json()
        if existing: raise HTTPException(409,'Для этой записи отзыв уже оставлен.')
        await sb('POST','/rest/v1/nail_reviews',json_body={'booking_id':bid,'telegram_id':user['id'],'client_name':b['client_name'][:150],'rating':rating,'body':text})
        return {'ok':True}

    @app.get('/api/admin/review-visits')
    async def visits(request: Request):
        await require_admin(request.headers.get('X-Telegram-Init-Data',''))
        rows=(await sb('GET','/rest/v1/nail_bookings',params={'status':'eq.confirmed','ends_at':'lte.'+datetime.now(timezone.utc).isoformat(),'select':'id,telegram_id,client_name,service_name,ends_at','order':'ends_at.desc','limit':'100'})).json()
        allowed=(await sb('GET','/rest/v1/nail_review_visits',params={'select':'booking_id','limit':'10000'})).json()
        ids={x['booking_id'] for x in allowed}
        return [{'id':b['id'],'client_name':b['client_name'],'service_name':b['service_name'],'ends_at':b['ends_at'],'confirmed':b['id'] in ids} for b in rows]

    @app.post('/api/admin/review-visits/{value}')
    async def confirm_visit(value: str, request: Request):
        user=await require_admin(request.headers.get('X-Telegram-Init-Data',''))
        b=await get_booking(value)
        if not finished(b): raise HTTPException(409, 'Можно подтвердить только прошедший визит с подтверждённой записью.')
        await sb('POST','/rest/v1/nail_review_visits',params={'on_conflict':'booking_id'},json_body={'booking_id':b['id'],'telegram_id':b['telegram_id'],'confirmed_by':user['id']},headers={'Prefer':'resolution=ignore-duplicates'})
        return {'ok':True}

    @app.delete('/api/admin/reviews/{value}')
    async def delete_review(value: str, request: Request):
        await require_admin(request.headers.get('X-Telegram-Init-Data',''))
        await sb('DELETE','/rest/v1/nail_reviews',params={'id':'eq.'+booking_id(value)})
        return {'ok':True}
