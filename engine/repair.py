"""Conservative, reversible repair of an existing empty HTML title in a trusted checkout."""
import argparse
import hashlib
import html
import json
import os
import re
import stat
import tempfile
from pathlib import Path
from contextlib import contextmanager
import fcntl

MAX = 2_000_000
TITLE = re.compile(r"(<title\s*>)\s*(</title\s*>)",re.I)
HEAD = re.compile(r"<head(?:\s[^>]*)?>(.*?)</head\s*>",re.I|re.S)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def target(root,relative):
    root=Path(root).resolve(strict=True)
    p=Path(relative)
    if p.is_absolute() or not p.parts or any(x in ("..",".git") for x in p.parts) or p.suffix.lower() not in (".html",".htm"):
        raise ValueError("Only relative static HTML paths outside .git are permitted")
    curr=root
    for part in p.parts:
        curr=curr/part
        if curr.is_symlink():raise ValueError("Symlink refused")
    if not curr.is_file() or not curr.resolve().is_relative_to(root):
        raise ValueError("File is not inside checkout")
    if curr.stat().st_size>MAX:raise ValueError("File exceeds size limit")
    return curr


def prepare(root,relative,title):
    if not isinstance(title,str) or not title.strip() or len(title)>150 or any(ord(c)<32 for c in title):
        raise ValueError("Approved title must be 1-150 characters without controls")
    p=target(root,relative)
    original=p.read_bytes()
    text=original.decode("utf-8")
    heads=list(HEAD.finditer(text))
    if len(heads)!=1:raise ValueError("Expected exactly one explicit head")
    head=heads[0]
    # Do not edit files with scripts, comments or templates in head: regex is intentionally narrow.
    if re.search(r"<!--|<script\b|<template\b|<style\b|{{|<\?",head.group(1),re.I):
        raise ValueError("Complex head requires a human-reviewed patch")
    matches=list(TITLE.finditer(head.group(1)))
    if len(matches)!=1 or len(re.findall(r"<title\b",head.group(1),re.I))!=1:
        raise ValueError("Expected exactly one existing empty title")
    m=matches[0]
    start,end=head.start(1)+m.start(),head.start(1)+m.end()
    updated=(text[:start]+m.group(1)+html.escape(title.strip(),quote=False)+m.group(2)+text[end:]).encode("utf-8")
    return {"version":1,"root":str(Path(root).resolve()),"path":relative,"title":title.strip(),
            "before_sha256":sha(original),"after_sha256":sha(updated),
            "before":original.decode("utf-8"),"after":updated.decode("utf-8")}


def atomic_write(path,data,mode):
    fd,name=tempfile.mkstemp(prefix=".kaimoi-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),mode); f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(name,path)
        directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(directory)
        finally:os.close(directory)
    finally:
        if os.path.exists(name):os.unlink(name)


@contextmanager
def locked(journal):
    p=Path(journal).absolute()
    fd=os.open(str(p)+".lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        yield p
    finally:os.close(fd)


def verify_plan(plan):
    if plan.get("version")!=1:raise ValueError("Invalid plan version")
    if sha(plan["before"].encode())!=plan["before_sha256"] or sha(plan["after"].encode())!=plan["after_sha256"]:
        raise ValueError("Plan hashes mismatch")
    p=target(plan["root"],plan["path"])
    return p


def apply(root,relative,title,journal,expected_before):
    with locked(journal) as j:
        if j.exists() or j.is_symlink():raise ValueError("Journal exists; use rollback or a new journal")
        plan=prepare(root,relative,title)
        if plan["before_sha256"]!=expected_before:raise ValueError("Source changed since review")
        p=verify_plan(plan)
        if j.resolve()==p or j.resolve().is_relative_to(Path(root).resolve()):
            raise ValueError("Keep journal outside checkout")
        mode=stat.S_IMODE(p.stat().st_mode)
        atomic_write(j,json.dumps(plan,ensure_ascii=False).encode(),0o600)
        if sha(p.read_bytes())!=expected_before:raise ValueError("Concurrent source change; journal retained")
        atomic_write(p,plan["after"].encode(),mode)
        if sha(p.read_bytes())!=plan["after_sha256"]:raise RuntimeError("Post-write verification failed")
        return {"status":"applied","path":relative,"before_sha256":expected_before,"after_sha256":plan["after_sha256"]}


def rollback(journal):
    with locked(journal) as j:
        if j.is_symlink() or not j.is_file() or j.stat().st_size>6*MAX:raise ValueError("Invalid journal")
        plan=json.loads(j.read_text(encoding="utf-8"));p=verify_plan(plan)
        actual=sha(p.read_bytes())
        if actual==plan["before_sha256"]:return {"status":"already_original","path":plan["path"]}
        if actual!=plan["after_sha256"]:raise ValueError("File changed after repair; refusing overwrite")
        atomic_write(p,plan["before"].encode(),stat.S_IMODE(p.stat().st_mode))
        if sha(p.read_bytes())!=plan["before_sha256"]:raise RuntimeError("Rollback verification failed")
        return {"status":"rolled_back","path":plan["path"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    for n in ("prepare","apply"):
        a=sub.add_parser(n);a.add_argument("root");a.add_argument("path");a.add_argument("--approved-title",required=True)
        if n=="apply":a.add_argument("--journal",required=True);a.add_argument("--expected-before",required=True)
    a=sub.add_parser("rollback");a.add_argument("--journal",required=True)
    x=p.parse_args()
    if x.cmd=="prepare":
        result=prepare(x.root,x.path,x.approved_title)
        result={k:v for k,v in result.items() if k not in ("before","after")}
    elif x.cmd=="apply":result=apply(x.root,x.path,x.approved_title,x.journal,x.expected_before)
    else:result=rollback(x.journal)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
