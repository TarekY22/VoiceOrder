from fastapi import FastAPI

app = FastAPI(title="VoiceOrder")


@app.get("/healthz")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
