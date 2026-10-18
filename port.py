import uvicorn
import os
from app import app   # ✅ bu joy muhim

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host='0.0.0.0', port=port)


