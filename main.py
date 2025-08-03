import asyncio
import logging
import os
import tempfile
import uuid
from enum import StrEnum
from pathlib import Path
from typing import Literal

import aiofiles.os
from fastapi import FastAPI, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


app = FastAPI()


_SCANNER_NAME = "airscan:w0:Brother DCP-L2540DW series"

_LETTER_WIDTH_MM = "215.9"
_LETTER_HEIGHT_MM = "279.4"

_OUTPUT_FILENAME_PATTERN = "scan-{id}.pdf"


app.mount("/static", StaticFiles(directory="static"))

@app.get("/")
async def root():
    return FileResponse("static/index.html")


class ScanFormat(StrEnum):
    PDF = "pdf"


class ScanDestination(StrEnum):
    DOWNLOAD = "download"


class ScanRequest(BaseModel):
    dpi: Literal[100, 200, 300] = 300
    scan_format: ScanFormat = ScanFormat.PDF
    destination: ScanDestination = ScanDestination.DOWNLOAD


@app.post("/scan")
async def post_scan(scan_req: ScanRequest, background_tasks: BackgroundTasks):
    return await scan(scan_req, background_tasks)

@app.get("/scan")
async def get_scan(background_tasks: BackgroundTasks):
    return await scan(ScanRequest(), background_tasks)

async def scan(scan_req: ScanRequest, background_tasks: BackgroundTasks):
    # TODO: move to aiofiles once it supports delete=False https://github.com/Tinche/aiofiles/issues/220
    with tempfile.TemporaryDirectory(delete=False) as d:
        filename = _OUTPUT_FILENAME_PATTERN.format(id=str(uuid.uuid4()))
        try:
            proc = await asyncio.create_subprocess_exec(
                "scanimage",
                "-d",
                _SCANNER_NAME,
                f"--format={scan_req.scan_format}",
                "-x",
                _LETTER_WIDTH_MM,
                "-y",
                _LETTER_HEIGHT_MM,
                "-o",
                filename,
                cwd=d,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await proc.communicate()

            contents = await aiofiles.os.listdir(d)
            logger.info(f"dir contents: {contents}")

            out_str = stdout.decode() if stdout else ""
            err_str = stderr.decode() if stderr else ""
            logger.info(f"scanimage stdout: {out_str}")
            logger.info(f"scanimage stderr: {err_str}")

            return FileResponse(
                Path(d, filename), media_type="application/pdf", filename=filename
            )
        finally:
            def cleanup():
                try:
                    os.remove(Path(d, filename))
                except FileNotFoundError:
                    pass
                os.rmdir(d)

            background_tasks.add_task(cleanup)


@app.get("/exec")
async def exec():
    async with aiofiles.tempfile.TemporaryDirectory() as d:
        filename = _OUTPUT_FILENAME_PATTERN.format(id=str(uuid.uuid4()))
        proc = await asyncio.create_subprocess_exec(
            "pwd",
            cwd=d,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

        stdout, stderr = await proc.communicate()

        contents = await aiofiles.os.listdir(d)
        logger.info(f"dir contents: {contents}")

        out_str = stdout.decode() if stdout else ""
        err_str = stderr.decode() if stderr else ""
        logger.info(f"scanimage stdout: {out_str}")
        logger.info(f"scanimage stderr: {err_str}")

        return {
            "out": out_str,
            "err": err_str,
        }



if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, port=8080, host="0.0.0.0")
