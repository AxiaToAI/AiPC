"""Net: веб-поиск с ПК + SSH."""
from __future__ import annotations
from .errors import denied


def web_search_pc(query: str, limit: int = 5) -> dict:
    try:
        from ddgs import DDGS  # type: ignore  # новый пакет duckduckgo-search
    except ImportError:
        try:
            from duckduckgo_search import DDGS  # type: ignore
        except ImportError as e:
            return {"ok": False, "error": f"нет поиска: {e}. pip install ddgs"}
    try:
        out = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=limit):
                out.append({"title": r.get("title"), "url": r.get("href"), "body": r.get("body")})
        return {"ok": True, "results": out}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def download_file(url: str, path: str, timeout: int = 120, max_mb: int = 0) -> dict:
    """Скачать файл по URL (без браузера). Лимит safety.max_download_mb (def 200)."""
    from pathlib import Path
    from urllib.parse import urlparse
    from urllib.request import Request, urlopen

    from .os_ops import check_free_space
    from .policy import check_path_allowed, safety_cfg

    ok, err = check_path_allowed(path)
    if not ok:
        return {"ok": False, "error": err}
    if not url.lower().startswith(("http://", "https://")):
        return {"ok": False, "error": "только http(s) URL"}
    try:
        size = 0
        try:
            cap_mb = max(1, min(10000, int(safety_cfg().get("max_download_mb", 200))))
        except Exception:
            cap_mb = 200
        eff_mb = cap_mb if not max_mb or max_mb <= 0 else min(max_mb, cap_mb)
        limit = eff_mb * 1024 * 1024
        p = Path(path).expanduser()
        if not p.suffix and (not p.exists() or p.is_dir()):
            name = Path(urlparse(url).path).name or "download.bin"
            p = p / name
        p.parent.mkdir(parents=True, exist_ok=True)
        ok, err = check_path_allowed(str(p))
        if not ok:
            return denied(err,"Choose an allowed destination.")
        # Never destroy or partially replace an existing destination.
        if p.exists():
            return {"ok":False,"reason":"conflict","error":"Destination already exists."}
        ok, err = check_free_space(str(p))
        if not ok:
            return {"ok": False, "reason": "no_space", "error": err}
        req = Request(url, headers={"User-Agent": "AiPC-downloader"})
        import tempfile, os
        fd,tmp=tempfile.mkstemp(prefix=".aipc-download-",dir=str(p.parent))
        pending=Path(tmp)
        try:
            with os.fdopen(fd,"wb") as f, urlopen(req, timeout=timeout) as r:
                while True:
                    chunk=r.read(1024*256)
                    if not chunk: break
                    size+=len(chunk)
                    if size>limit:
                        return {"ok":False,"reason":"too_big","error":f"File exceeds {eff_mb} MiB limit."}
                    f.write(chunk)
            ok,err=check_path_allowed(str(p))
            if not ok: return denied(err,"Choose an allowed destination.")
            # Create only if absent, so a concurrent file cannot be overwritten.
            os.link(pending,p)
        finally:
            pending.unlink(missing_ok=True)
        return {"ok": True, "path": str(p), "bytes": size}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _ssh_connect(host: str, username: str, key_path=None, password=None, port: int = 22, timeout: int = 30):
    """Connect only to a human-configured host with a verified host key."""
    import paramiko
    from .config import load_config
    saved=(load_config().get("ssh_hosts") or {}).get(host)
    if not isinstance(saved,dict):
        raise ValueError("SSH host is not configured by the operator.")
    configured_port=int(saved.get("port",22))
    if int(port)!=configured_port:
        raise ValueError("SSH port does not match the configured connection.")
    if saved.get("username") and username!=saved["username"]:
        raise ValueError("SSH username does not match configuration.")
    if password is not None:
        raise ValueError("Passwords cannot be supplied through MCP tools.")
    c=paramiko.SSHClient()
    c.load_system_host_keys()
    c.set_missing_host_key_policy(paramiko.RejectPolicy())
    credential=saved.get("key_path")
    c.connect(host,port=configured_port,username=username,key_filename=credential,
              timeout=max(1,min(60,int(timeout))),allow_agent=True,look_for_keys=True)
    return c


def ssh_exec(host: str, username: str, cmd: str, key_path: str | None = None, password: str | None = None, port: int = 22, timeout: int = 30) -> dict:
    try:
        import paramiko  # type: ignore  # noqa (проверка зависимости)
    except ImportError:
        return {"ok": False, "reason": "missing_dep", "error": "нет paramiko. pip install paramiko"}
    from .policy import check_cmd_allowed

    ok, err = check_cmd_allowed(cmd)
    if not ok:
        return denied(err, "убери запрещённый фрагмент или переформулируй команду")
    try:
        c = _ssh_connect(host, username, key_path, password, port, timeout)
        try:
            _, stdout, stderr = c.exec_command(cmd, timeout=timeout)
            out = stdout.read().decode("utf-8", errors="replace")
            err = stderr.read().decode("utf-8", errors="replace")
        finally:
            c.close()
        return {"ok": True, "output": (out + err)[-20000:]}
    except Exception as e:
        return {"ok": False, "reason": "error", "error": str(e)[:500]}


def _ssh_saved(host: str) -> tuple:
    """key_path, port из конфига. Безопасно для кривого port."""
    from .config import load_config

    saved = (load_config().get("ssh_hosts") or {}).get(host, {})
    try:
        port = int(saved.get("port", 22))
    except (TypeError, ValueError):
        port = 22
    return saved.get("key_path"), port


def ssh_sftp_get(host: str, username: str, remote: str, local: str, timeout: int = 60) -> dict:
    """Забрать файл по SSH (remote -> local)."""
    from pathlib import Path

    from .policy import check_path_allowed

    ok, err = check_path_allowed(local)
    if not ok:
        return denied(err, "выбери путь вне запретных (safety.deny_paths в ~/.aipc/config.yaml)")
    try:
        import paramiko  # type: ignore  # noqa
    except ImportError:
        return {"ok": False, "reason": "missing_dep", "error": "нет paramiko. pip install paramiko"}
    try:
        key_path, port = _ssh_saved(host)
        c = _ssh_connect(host, username, key_path, None, port, timeout)
        try:
            sftp = c.open_sftp()
            try:
                remote_size = 0
                try:
                    remote_size = sftp.stat(remote).st_size or 0
                except Exception:
                    pass
                from .policy import safety_cfg as _scfg

                _cap_mb = _scfg().get("max_download_mb", 200)
                try:
                    _cap = max(1, min(10000, int(_cap_mb))) * 1024 * 1024
                except Exception:
                    _cap = 200 * 1024 * 1024
                if remote_size and remote_size > _cap:
                    return {"ok": False, "reason": "too_big",
                            "error": f"файл больше лимита {_cap // (1024 * 1024)} МБ"}
                p = Path(local).expanduser()
                if not p.suffix and (not p.exists() or p.is_dir()):
                    p = p / Path(remote).name
                p.parent.mkdir(parents=True, exist_ok=True)
                from .os_ops import check_free_space

                ok, err = check_free_space(str(p), remote_size)
                if not ok:
                    return {"ok": False, "reason": "no_space", "error": err}
                sftp.get(remote, str(p))
            finally:
                try:
                    sftp.close()
                except Exception:
                    pass
        finally:
            c.close()
        return {"ok": True, "remote": remote, "local": str(p), "bytes": p.stat().st_size}
    except FileNotFoundError:
        return {"ok": False, "reason": "not_found", "error": f"нет файла на сервере: {remote}"}
    except Exception as e:
        return {"ok": False, "reason": "error", "error": str(e)[:500]}


def ssh_sftp_put(host: str, username: str, local: str, remote: str, timeout: int = 60) -> dict:
    """Положить файл по SSH (local -> remote)."""
    from pathlib import Path

    from .policy import check_path_allowed

    ok, err = check_path_allowed(local)
    if not ok:
        return denied(err, "выбери путь вне запретных (safety.deny_paths в ~/.aipc/config.yaml)")
    try:
        import paramiko  # type: ignore  # noqa
    except ImportError:
        return {"ok": False, "reason": "missing_dep", "error": "нет paramiko. pip install paramiko"}
    try:
        p = Path(local).expanduser()
        if not p.is_file():
            return {"ok": False, "reason": "not_found", "error": f"нет локального файла: {local}"}
        key_path, port = _ssh_saved(host)
        c = _ssh_connect(host, username, key_path, None, port, timeout)
        try:
            sftp = c.open_sftp()
            try:
                sftp.put(str(p), remote)
            finally:
                try:
                    sftp.close()
                except Exception:
                    pass
        finally:
            c.close()
        return {"ok": True, "local": str(p), "remote": remote, "bytes": p.stat().st_size}
    except Exception as e:
        return {"ok": False, "reason": "error", "error": str(e)[:500]}
