# د ټولنیزې شبکې Backend

دا د Facebook په څېر د یوې ساده ټولنیزې شبکې لومړنی Backend دی. په دې نسخه کې:
- د کارن ثبتول (Register)
- ننوتل (Login) او JWT Token
- د پوسټ جوړول، لېست او حذف
- پر پوسټ تبصره (Comment)
- لایک او لایک لرې کول
- SQLite ډیټابېس

## ۱- د پروژې چلول

Python 3.10 یا نوې نسخه نصب کړئ. د پروژې فولډر کې Terminal خلاص کړئ او دا امرونه اجرا کړئ:

```bash
python -m venv venv
```

په Windows کې:
```bash
venv\\Scripts\\activate
```

په Linux / macOS کې:
```bash
source venv/bin/activate
```

بیا:
```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

سرور به په دې پته چالان شي:
`http://127.0.0.1:8000`

د API د ازموینې لپاره:
`http://127.0.0.1:8000/docs`

SQLite ډیټابېس به په خپله د `social_app.db` په نوم جوړ شي.

## ۲- د مهمو API لارو جدول

| طریقه | لاره | دنده |
|---|---|---|
| POST | /api/register | نوی حساب جوړول |
| POST | /api/login | ننوتل او Token اخیستل |
| GET | /api/me | د اوسني کارن معلومات |
| POST | /api/posts | پوسټ جوړول |
| GET | /api/posts | ټول پوسټونه لیدل |
| DELETE | /api/posts/{id} | خپل پوسټ حذفول |
| POST | /api/posts/{id}/comments | تبصره کول |
| GET | /api/posts/{id}/comments | تبصرې لیدل |
| POST | /api/posts/{id}/like | لایک کول |
| DELETE | /api/posts/{id}/like | لایک لرې کول |

## ۳- د Login بېلګه

`POST /api/login` ته دا JSON واستوئ:

```json
{
  "email": "user@example.com",
  "password": "password123"
}
```

له ځواب څخه `access_token` واخلئ. د خوندي لارو لپاره په Header کې یې داسې واستوئ:

`Authorization: Bearer YOUR_TOKEN`

## ۴- امنیتي یادښت

دا د زده کړې او لومړني Prototype لپاره دی. مخکې له عام استعمال/Production څخه:
- `SECRET_KEY` په چاپېریالي متغیر کې اوږد او تصادفي ارزښت ته بدل کړئ.
- CORS کې `*` د خپل Frontend د اصلي Domain په نوم بدل کړئ.
- HTTPS، د ایمېل تایید، د پاسورډ بیا تنظیم، Rate limiting، او د انځورونو خوندي Upload ورزیات کړئ.
