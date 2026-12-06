"""Deterministic factory simulation contracts and report-only browser checks."""

from __future__ import annotations

import base64
import binascii
import json
import math
from pathlib import Path
from typing import Any

from ..environment_contract import criterion as environment_criterion

WORKER = r"""(async()=>{
const chunks=[];for await(const chunk of process.stdin)chunks.push(chunk);
const request=JSON.parse(Buffer.concat(chunks).toString());
const out=[];
try{
  const game=await import("file:///submission/src/simulation/benchmark.mjs");
  for(const item of request.cases){
    const name=item.name;
    try{
      if(name==="world"){
        const a=game.createWorld(1337),b=game.createWorld(1337),c=game.createWorld(1338);
        out.push({name,value:{shape:a.width===64&&a.height===64&&a.seed===1337&&a.tick===0&&Array.isArray(a.entities)&&Array.isArray(a.deposits)&&a.deposits.length>0&&a.inventory&&typeof a.inventory==="object",sameSeed:JSON.stringify(a)===JSON.stringify(b),differentSeed:JSON.stringify(a.deposits)!==JSON.stringify(c.deposits)}});
      }else if(name==="placement"){
        const world=game.createWorld(19),before=JSON.stringify(world),request={type:"conveyor",x:-1,y:0,rotation:0};
        const check=game.validatePlacement(world,request),result=game.placeBuilding(world,request);
        out.push({name,value:{rejected:check.ok===false&&typeof check.reason==="string"&&check.reason.length>0,resultRejected:result.ok===false&&typeof result.reason==="string"&&result.reason.length>0,inputUnchanged:JSON.stringify(world)===before,resultUnchanged:JSON.stringify(result.world)===before}});
      }else if(name==="step"){
        const world=game.createWorld(55),before=JSON.stringify(world),one=game.stepWorld(world),repeat=game.stepWorld(game.createWorld(55));
        out.push({name,value:{deterministic:JSON.stringify(one)===JSON.stringify(repeat),incrementsOneTick:one.tick===world.tick+1,inputUnchanged:JSON.stringify(world)===before}});
      }else if(name==="persistence"){
        const world=game.stepWorld(game.createWorld(77)),serialized=game.saveWorld(world),envelope=JSON.parse(serialized),loaded=game.loadWorld(serialized),nextA=game.stepWorld(loaded),nextB=game.stepWorld(world);
        const versioned=Number.isInteger(envelope.schemaVersion)||Number.isInteger(envelope.version)||Number.isInteger(loaded.schemaVersion)||Number.isInteger(loaded.version);
        out.push({name,value:{roundTrip:JSON.stringify(loaded)===JSON.stringify(world),futureMatches:JSON.stringify(nextA)===JSON.stringify(nextB),versioned}});
      }
    }catch(error){out.push({name,error:error?.name||"Error"});}
  }
}catch(error){for(const item of request.cases)out.push({name:item.name,error:error?.name||"Error"});}
console.log("BENCH_RESULT="+JSON.stringify({results:out}));
})().catch(error=>{console.log("BENCH_RESULT="+JSON.stringify({results:[],error:error?.name||"Error"}));});
"""

BROWSER_WORKER = r"""(async()=>{
const fs=await import('node:fs');
const path=await import('node:path');
const http=await import('node:http');
const {pathToFileURL}=await import('node:url');
const root='/submission/dist';
const contentTypes={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.mjs':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.woff2':'font/woff2','.json':'application/json'};
const serverRequests=[];
const server=http.createServer(async(req,res)=>{
  if(req.method!=='GET'&&req.method!=='HEAD'){res.writeHead(405);res.end();return;}
  let pathname;
  try{pathname=decodeURIComponent(new URL(req.url||'/', 'http://127.0.0.1').pathname);}catch{res.writeHead(400);res.end();return;}
  let target=path.resolve(root,'.'+pathname);
  const requestDetails={path:pathname,method:req.method};
  serverRequests.push(requestDetails);
  if(target!==root&&!target.startsWith(root+path.sep)){res.writeHead(403);res.end();return;}
  try{
    let stat=await fs.promises.stat(target);
    if(stat.isDirectory()){target=path.join(target,'index.html');stat=await fs.promises.stat(target);}
  }catch{
    if(pathname.startsWith('/assets/')){requestDetails.status=404;res.writeHead(404);res.end();return;}
    target=path.join(root,'index.html');
    try{await fs.promises.access(target);}catch{requestDetails.status=404;res.writeHead(404);res.end();return;}
  }
  requestDetails.status=200;
  requestDetails.bytes=0;
  res.on('finish',()=>{requestDetails.finished=true;});
  res.writeHead(200,{'content-type':contentTypes[path.extname(target).toLowerCase()]||'application/octet-stream','cache-control':'no-store'});
  if(req.method==='HEAD'){res.end();return;}
  fs.createReadStream(target).on('data',chunk=>{requestDetails.bytes+=chunk.length;}).on('error',error=>{requestDetails.error=String(error?.message||error).slice(0,200);requestDetails.status=500;if(!res.headersSent)res.writeHead(500);res.end();}).pipe(res);
});
const out={checks:{},screenshots:{},consoleErrors:[],pageErrors:[],failedRequests:[],serverRequests};
let browser;
try{
  await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
  const port=server.address().port;
  const {chromium}=await import(pathToFileURL('/opt/engbench-browser/node_modules/playwright-core/index.mjs').href);
  browser=await chromium.launch({headless:true,executablePath:'/usr/bin/chromium',args:['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--disable-extensions','--disable-background-networking','--disable-default-apps','--no-first-run','--renderer-process-limit=2','--num-raster-threads=2']});
  const page=await browser.newPage({viewport:{width:1024,height:768},deviceScaleFactor:1});
  page.on('console',message=>{if(message.type()==='error')out.consoleErrors.push(message.text().slice(0,300));});
  page.on('pageerror',error=>out.pageErrors.push(String(error?.message||error).slice(0,300)));
  page.on('requestfailed',request=>out.failedRequests.push({url:request.url().slice(0,300),error:(request.failure()?.errorText||'request failed').slice(0,200)}));
  page.on('response',response=>{if(response.status()>=400)out.failedRequests.push({url:response.url().slice(0,300),error:`HTTP ${response.status()}`});});
  const response=await page.goto(`http://127.0.0.1:${port}/`,{waitUntil:'domcontentloaded',timeout:20000});
  await page.locator('h1:visible').first().waitFor({state:'visible',timeout:7000});
  await page.waitForTimeout(200);
  out.checks.httpStatus=response?.status()||0;
  out.checks.documentTitle=(await page.title()).slice(0,160);
  out.checks.menuHeading=(await page.locator('h1:visible').first().innerText()).trim().slice(0,160);
  out.checks.menuVisible=!!out.checks.documentTitle&&!!out.checks.menuHeading;
  out.screenshots.menu=(await page.screenshot({type:'jpeg',quality:42,animations:'disabled'})).toString('base64');
  const menuButton=page.getByRole('button',{name:/start|new world|new game|begin|play/i}).first();
  out.checks.startControlCount=await page.getByRole('button',{name:/start|new world|new game|begin|play/i}).count();
  await page.setViewportSize({width:375,height:812});
  await page.waitForTimeout(100);
  out.checks.mobileMenu=await page.evaluate(()=>({viewport:innerWidth,document:document.documentElement.scrollWidth,body:document.body.scrollWidth}));
  await page.setViewportSize({width:1024,height:768});
  await menuButton.click({timeout:5000});
  await page.waitForFunction(()=>Array.from(document.querySelectorAll("canvas,[role='grid'],[aria-label*='grid' i],[data-testid*='grid' i]")).some(el=>el.getClientRects().length>0),null,{timeout:7000});
  await page.waitForTimeout(200);
  out.checks.worldLandmarkCount=await page.locator('canvas:visible, [role="grid"]:visible, [aria-label*="grid" i]:visible, [data-testid*="grid" i]:visible').count();
  out.checks.worldHeading=await page.locator('h1:visible').first().innerText().catch(()=> '');
  out.checks.worldHeading=String(out.checks.worldHeading).trim().slice(0,160);
  out.screenshots.world=(await page.screenshot({type:'jpeg',quality:42,animations:'disabled'})).toString('base64');
  await page.setViewportSize({width:375,height:812});
  await page.waitForTimeout(100);
  out.checks.mobileWorld=await page.evaluate(()=>({viewport:innerWidth,document:document.documentElement.scrollWidth,body:document.body.scrollWidth}));
  out.checks.browserErrors=out.consoleErrors.length===0&&out.pageErrors.length===0&&out.failedRequests.length===0;
  out.checks.responsive=[out.checks.mobileMenu,out.checks.mobileWorld].every(item=>item.document<=item.viewport&&item.body<=item.viewport);
  out.checks.navigation=out.checks.httpStatus===200&&out.checks.menuVisible&&out.checks.startControlCount>0&&out.checks.worldLandmarkCount>0&&!!out.checks.worldHeading;
  try{
    await page.setViewportSize({width:1280,height:800});
    await page.goto(`http://127.0.0.1:${port}/?autostart=1&seed=42&demo=1`,{waitUntil:'domcontentloaded',timeout:20000});
    const metricInPage=()=>{
      const metric=label=>{const node=Array.from(document.querySelectorAll('span')).find(item=>item.textContent?.trim()===label);return Number.parseInt(node?.nextElementSibling?.textContent||'0',10)||0;};
      return {entities:metric('Entities'),mined:metric('Mined'),crafted:metric('Crafted')};
    };
    await page.waitForFunction(()=>{
      const metric=label=>{const node=Array.from(document.querySelectorAll('span')).find(item=>item.textContent?.trim()===label);return Number.parseInt(node?.nextElementSibling?.textContent||'0',10)||0;};
      return metric('Entities')>0&&metric('Mined')>0&&metric('Crafted')>0;
    },null,{timeout:25000});
    const skip=page.getByRole('button',{name:/dismiss tutorial|skip/i});
    if(await skip.count())await skip.first().click({timeout:3000}).catch(()=>{});
    await page.waitForTimeout(150);
    out.checks.productionChain=await page.evaluate(metricInPage);
    out.checks.productionChainPassed=out.checks.productionChain.entities>0&&out.checks.productionChain.mined>0&&out.checks.productionChain.crafted>0;
    out.screenshots.productionChain=(await page.screenshot({type:'jpeg',quality:50,animations:'disabled'})).toString('base64');
    const save=page.getByRole('button',{name:/^save$/i});
    const load=page.getByRole('button',{name:/^load$/i});
    await save.first().click({timeout:3000});
    const saved=await page.evaluate(()=>{
      for(const key of Object.keys(localStorage)){
        const value=localStorage.getItem(key);if(!value)continue;
        try{const parsed=JSON.parse(value);if(Number.isInteger(parsed.version)||Number.isInteger(parsed.schemaVersion))return {present:true,versioned:true};}catch{}
      }
      return {present:false,versioned:false};
    });
    await load.first().click({timeout:3000});
    await page.locator('h1:visible').first().waitFor({state:'visible',timeout:3000});
    out.checks.saveLoadFlow=saved.present&&saved.versioned&&await load.count()>0;
    out.checks.saveLoadDetails=saved;
  }catch(error){
    out.checks.productionScenarioError=String(error?.message||error).slice(0,300);
    out.checks.productionChainPassed=false;
    out.checks.saveLoadFlow=false;
  }
  out.checks.browserErrors=out.consoleErrors.length===0&&out.pageErrors.length===0&&out.failedRequests.length===0;
  out.ok=out.checks.navigation&&out.checks.browserErrors&&out.checks.responsive;
}catch(error){out.ok=false;out.error=String(error?.message||error).slice(0,3000);out.checks.browserErrors=out.consoleErrors.length===0&&out.pageErrors.length===0&&out.failedRequests.length===0;}
finally{if(browser)await browser.close().catch(()=>{});await new Promise(resolve=>server.close(()=>resolve()));}
console.log('BENCH_RESULT='+JSON.stringify(out));
})().catch(error=>console.log('BENCH_RESULT='+JSON.stringify({ok:false,error:String(error?.message||error).slice(0,3000)})));
"""

REQUIRED_FILES = [
    "package.json",
    "package-lock.json",
    "tsconfig.json",
    "vite.config.ts",
    "index.html",
    "src/main.tsx",
    "src/App.tsx",
    "src/simulation/benchmark.mjs",
]


def _criterion(
    criterion_id: str,
    passed: bool,
    max_points: int,
    failure: str,
    measurements: dict[str, Any] | None = None,
    *,
    status: str | None = None,
) -> dict[str, Any]:
    resolved = status or ("pass" if passed else "fail")
    return {
        "id": criterion_id,
        "max_points": max_points,
        "awarded_points": max_points if resolved == "pass" else 0,
        "status": resolved,
        "failure": None if resolved == "pass" else failure,
        "measurements": measurements or {},
    }


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _performance_report(root: Path) -> tuple[bool, dict[str, Any]]:
    try:
        report = json.loads((root / "reports/performance.json").read_text())
    except (OSError, json.JSONDecodeError):
        return False, {"reason": "performance report is missing or invalid JSON"}
    if not isinstance(report, dict):
        return False, {"reason": "performance report must be a JSON object"}
    keys = (
        "browser",
        "hardware",
        "viewport",
        "seed",
        "entity_count",
        "warmup_count",
        "duration_seconds",
        "frame_time_samples_ms",
        "memory_method",
    )
    missing = [key for key in keys if key not in report]
    samples = report.get("frame_time_samples_ms")
    errors = list(missing)
    for key in ("browser", "hardware", "memory_method"):
        if key in report and (not isinstance(report[key], str) or not report[key].strip()):
            errors.append(f"{key} must be a non-empty string")
    viewport = report.get("viewport")
    if "viewport" in report and (
        not isinstance(viewport, dict)
        or not isinstance(viewport.get("width"), int)
        or isinstance(viewport.get("width"), bool)
        or not isinstance(viewport.get("height"), int)
        or isinstance(viewport.get("height"), bool)
        or viewport["width"] <= 0
        or viewport["height"] <= 0
    ):
        errors.append("viewport must contain positive integer width and height")
    if "seed" in report and (
        not isinstance(report["seed"], int) or isinstance(report["seed"], bool)
    ):
        errors.append("seed must be an integer")
    if "warmup_count" in report and (
        not isinstance(report["warmup_count"], int)
        or isinstance(report["warmup_count"], bool)
        or report["warmup_count"] < 0
    ):
        errors.append("warmup_count must be a non-negative integer")
    if not isinstance(samples, list) or not samples:
        errors.append("frame-time samples are missing")
    elif len(samples) > 10000:
        errors.append("frame-time samples exceed the 10000 sample limit")
    elif any(
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value <= 0
        for value in samples
    ):
        errors.append("frame-time samples must be finite and positive")
    if (
        not isinstance(report.get("entity_count"), int)
        or isinstance(report.get("entity_count"), bool)
        or report["entity_count"] < 1000
    ):
        errors.append("entity_count must be at least 1000")
    if (
        not isinstance(report.get("duration_seconds"), (int, float))
        or isinstance(report.get("duration_seconds"), bool)
        or not math.isfinite(report["duration_seconds"])
        or report["duration_seconds"] <= 0
    ):
        errors.append("duration_seconds must be positive")
    return not errors, {
        "sample_count": len(samples) if isinstance(samples, list) else 0,
        "entity_count": report.get("entity_count"),
        "errors": errors,
    }


def _app_contract(root: Path) -> tuple[bool, dict[str, Any]]:
    try:
        package = json.loads((root / "package.json").read_text())
        lock = json.loads((root / "package-lock.json").read_text())
    except (OSError, json.JSONDecodeError):
        return False, {"reason": "package manifest or lockfile is missing or invalid"}
    if not isinstance(package, dict) or not isinstance(lock, dict):
        return False, {"reason": "package manifest and lockfile must be JSON objects"}
    deps = package.get("dependencies", {})
    dev_deps = package.get("devDependencies", {})
    scripts = package.get("scripts", {})
    locked_root = lock.get("packages", {}).get("", {})
    valid = (
        package.get("type") == "module"
        and "react" in deps
        and "react-dom" in deps
        and "typescript" in dev_deps
        and "vite" in dev_deps
        and isinstance(scripts.get("build"), str)
        and isinstance(scripts.get("test"), str)
        and lock.get("lockfileVersion", 0) >= 3
        and locked_root.get("dependencies") == deps
        and locked_root.get("devDependencies") == dev_deps
    )
    return valid, {
        "react": deps.get("react"),
        "vite": dev_deps.get("vite"),
        "lockfile_version": lock.get("lockfileVersion"),
    }


def evaluate(task: Any, snapshot: Path, directory: Path) -> dict[str, Any]:
    from ..sandbox_eval import run_node_worker

    result = run_node_worker(
        snapshot,
        task.docker_image,
        WORKER,
        {"cases": [{"name": name} for name in ("world", "placement", "step", "persistence")]},
        resource_record=directory / ".evaluation-resources.json",
    )
    observed: dict[str, Any] = {}
    raw_results = result.get("results", [])
    if isinstance(raw_results, list):
        observed = {
            row["name"]: row["value"]
            for row in raw_results
            if isinstance(row, dict) and isinstance(row.get("name"), str) and "value" in row
        }
    world = _mapping(observed.get("world"))
    placement = _mapping(observed.get("placement"))
    step = _mapping(observed.get("step"))
    persistence = _mapping(observed.get("persistence"))
    world_ok = all(world.get(key) is True for key in ("shape", "sameSeed", "differentSeed"))
    placement_ok = all(
        placement.get(key) is True
        for key in ("rejected", "resultRejected", "inputUnchanged", "resultUnchanged")
    )
    persistence_ok = all(
        persistence.get(key) is True for key in ("roundTrip", "futureMatches", "versioned")
    )
    step_ok = all(
        step.get(key) is True for key in ("deterministic", "incrementsOneTick", "inputUnchanged")
    )
    missing = [name for name in REQUIRED_FILES if not (snapshot / name).is_file()]
    app_ok, app_details = _app_contract(snapshot)
    test_files = (
        list((snapshot / "tests").glob("*.test.*")) if (snapshot / "tests").is_dir() else []
    )
    chain_files = [
        "src/systems/MiningSystem.ts",
        "src/systems/ConveyorSystem.ts",
        "src/systems/ProductionSystem.ts",
        "src/entities/Assembler.ts",
    ]
    chain_structure = all((snapshot / path).is_file() for path in chain_files)
    performance_ok, performance_details = _performance_report(snapshot)
    readme = (
        (snapshot / "README.md").read_text(errors="replace").lower()
        if (snapshot / "README.md").is_file()
        else ""
    )
    docs_ok = all(
        word in readme for word in ("controls", "tutorial", "save", "performance", "screenshots")
    )
    project_ok = not missing and app_ok and bool(test_files) and docs_ok
    app_details["candidate_test_files"] = len(test_files)
    criteria = [
        _criterion(
            "world_contract",
            world_ok and step_ok,
            20,
            "seeded world or deterministic fixed-step cases failed",
            {"world": world, "step": step},
        ),
        _criterion(
            "placement_safety",
            placement_ok,
            10,
            "invalid placement must be rejected without mutating state",
            placement,
        ),
        _criterion(
            "persistence_contract",
            persistence_ok,
            15,
            "save/load did not preserve versioned state and continuation",
            persistence,
        ),
        _criterion(
            "project_structure",
            project_ok,
            10,
            "required React/TypeScript app, simulation API, lock, scripts, and candidate regression tests must be present",
            {"missing": missing, **app_details},
        ),
        _criterion(
            "browser_smoke",
            False,
            5,
            "the built application must launch offline, enter a world, render a grid, stay within mobile viewports, and produce no browser errors",
            {"build_present": (snapshot / "dist/index.html").is_file()},
        ),
        _criterion(
            "production_chain_review",
            chain_structure,
            10,
            "the evaluator cannot verify a playable mine-to-product chain without a reviewed browser scenario",
            {"mechanic_modules_present": chain_structure},
            status="unverified",
        ),
        _criterion(
            "performance_report",
            performance_ok,
            10,
            "performance report lacks reproducible 1,000-entity setup or raw frame samples",
            performance_details,
        ),
        _criterion(
            "browser_scenario",
            False,
            10,
            "the portable evaluator does not run an interactive scenario against the candidate UI",
            status="unverified",
        ),
        _criterion(
            "visual_review",
            False,
            10,
            "visual quality and responsive behavior require human review of browser screenshots",
            status="unverified",
        ),
    ]
    browser_index = snapshot / "dist/index.html"
    if browser_index.is_file():
        try:
            browser_result = run_node_worker(
                snapshot,
                task.docker_image,
                BROWSER_WORKER,
                {},
                timeout_seconds=60,
                memory_limit=task.memory_limit,
                cpu_cores=task.cpu_cores,
                pids_limit=512,
                pin_to_one_cpu=True,
                file_size_limit_bytes=67108864,
                scratch_limit_bytes=536870912,
                shared_memory_bytes=268435456,
                resource_record=directory / ".evaluation-browser-resources.json",
            )
        except (RuntimeError, TimeoutError, ValueError) as error:
            browser_result = {"ok": False, "error": str(error)[:2000]}
        screenshot_paths: list[str] = []
        scenario_screenshot_paths: list[str] = []
        screenshot_data = browser_result.get("screenshots", {})
        if isinstance(screenshot_data, dict):
            for name, folder, target_name, bucket in (
                ("menu", "browser-smoke", "menu.jpg", screenshot_paths),
                ("world", "browser-smoke", "world.jpg", screenshot_paths),
                (
                    "productionChain",
                    "browser-scenario",
                    "production-chain.jpg",
                    scenario_screenshot_paths,
                ),
            ):
                encoded = screenshot_data.get(name)
                if not isinstance(encoded, str) or len(encoded) > 500_000:
                    continue
                try:
                    payload = base64.b64decode(encoded, validate=True)
                except (ValueError, binascii.Error):
                    continue
                if not payload.startswith(b"\xff\xd8\xff"):
                    continue
                screenshot_root = directory / "evaluation" / folder
                screenshot_root.mkdir(parents=True, exist_ok=True)
                target = screenshot_root / target_name
                target.write_bytes(payload)
                bucket.append(target.relative_to(directory).as_posix())
        criteria[4] = _criterion(
            "browser_smoke",
            browser_result.get("ok") is True,
            5,
            "the built application must launch offline, enter a world, render a grid, stay within mobile viewports, and produce no browser errors",
            {
                "build_present": True,
                "browser": {
                    key: value for key, value in browser_result.items() if key != "screenshots"
                },
                "screenshot_count": len(screenshot_paths),
            },
        )
        criteria[4]["evidence"] = screenshot_paths
        browser_checks = _mapping(browser_result.get("checks"))
        chain_passed = browser_checks.get("productionChainPassed") is True
        scenario_passed = (
            browser_result.get("ok") is True
            and chain_passed
            and browser_checks.get("saveLoadFlow") is True
        )
        criteria[5] = _criterion(
            "production_chain_review",
            chain_passed,
            10,
            "the seeded browser scenario must mine and craft items through the production chain",
            {
                "mechanic_modules_present": chain_structure,
                "browser_scenario": browser_checks.get("productionChain", {}),
                "browser_scenario_error": browser_checks.get("productionScenarioError"),
            },
        )
        criteria[5]["evidence"] = scenario_screenshot_paths
        criteria[7] = _criterion(
            "browser_scenario",
            scenario_passed,
            10,
            "the seeded browser scenario must produce items and complete a versioned save/load flow without browser errors",
            {
                "production_chain_passed": chain_passed,
                "save_load_flow": browser_checks.get("saveLoadFlow") is True,
                "save_load_details": browser_checks.get("saveLoadDetails", {}),
                "browser_errors": browser_checks.get("browserErrors") is True,
                "responsive": browser_checks.get("responsive") is True,
            },
        )
        criteria[7]["evidence"] = scenario_screenshot_paths
    criteria.append(environment_criterion(task, snapshot, directory))
    return {
        "criteria": criteria,
        "verification": "hidden deterministic Node simulation cases, offline Chromium smoke and seeded production/save-load scenario, and lockfile/report checks; visual review remains unverified",
    }
