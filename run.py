"""Start the local CineMatch server."""
import uvicorn
if __name__ == '__main__':
    print('CineMatch: http://127.0.0.1:8000 | API: http://127.0.0.1:8000/docs')
    uvicorn.run('main:app', host='127.0.0.1', port=8000, reload=False, proxy_headers=False)
