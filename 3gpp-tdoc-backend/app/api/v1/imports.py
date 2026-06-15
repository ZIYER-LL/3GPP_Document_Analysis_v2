from fastapi import APIRouter

router = APIRouter(tags=["imports-stub"])

@router.get("/__stub__/imports")
def imports_stub_health():
    return {
        "status": "ok",
        "module": "imports",
        "note": "temporary stub restored after git clean"
    }
