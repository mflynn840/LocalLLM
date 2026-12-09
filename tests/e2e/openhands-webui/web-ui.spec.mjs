import { test as base, expect } from "@playwright/test";

const sessionKey = "playwright-session-key";
const conversationId = "9f497895-c28e-4898-8d2b-123456789abc";
const qwenAlias = "qwen4-35b-a3b-heretic";
const llamaAlias = "llama-3.1-8b";
const quantId = (alias, quant, context = 32768) => `openhands-${alias}-q${quant}-ctx${context}`;

function makeModels(downloadedLlama = false) {
  return [
    {
      alias: qwenAlias,
      label: "Qwen4 35B A3B Heretic",
      quant: "Q4_K_M",
      default_context: 32768,
      context_limit: 250000,
      quantizations: [
        { quant: "Q4_K_M", downloaded: true, routed: true, downloadable: true, status: "loaded", model_id: quantId(qwenAlias, "Q4_K_M") },
        { quant: "Q5_K_M", downloaded: true, routed: false, downloadable: true, status: "unloaded", model_id: quantId(qwenAlias, "Q5_K_M") },
        { quant: "Q6_K", downloaded: false, routed: false, downloadable: true, status: "not_downloaded", model_id: quantId(qwenAlias, "Q6_K") },
      ],
    },
    {
      alias: llamaAlias,
      label: "Llama 3.1 8B",
      quant: "Q4_K_M",
      default_context: 32768,
      context_limit: 131072,
      quantizations: [
        { quant: "Q4_K_M", downloaded: downloadedLlama, routed: downloadedLlama, downloadable: true, status: downloadedLlama ? "loaded" : "not_downloaded", model_id: quantId(llamaAlias, "Q4_K_M") },
      ],
    },
    {
      alias: "nemotron-mini",
      label: "Nemotron Mini",
      quant: "Q4_K_M",
      default_context: 32768,
      context_limit: 65536,
      quantizations: [
        { quant: "Q4_K_M", downloaded: false, routed: false, downloadable: false, status: "not_downloaded", model_id: quantId("nemotron-mini", "Q4_K_M") },
      ],
    },
  ];
}

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: "application/json",
    headers: { "Cache-Control": "no-store" },
    body: JSON.stringify(body),
  });
}

const test = base.extend({
  openHands: async ({ page }, use, testInfo) => {
    const state = {
      models: makeModels(testInfo.title.startsWith("switches models")),
      executionAvailable: true,
      activeContext: 81920,
      rejectContextUpdate: false,
      activeWorkspace: "/home/michael/AI/LocalLLM",
      rejectWorkspaceUpdate: false,
      failConversationRead: false,
      registeredWorkspaces: [],
      calls: [],
    };

    await page.addInitScript((key) => {
      localStorage.setItem("openhands-agent-server-config", JSON.stringify({ sessionApiKey: key }));
    }, sessionKey);

    await page.route("**/canvas/local-execution/status", async (route) => {
      state.calls.push({ path: "/canvas/local-execution/status", headers: route.request().headers() });
      await json(route, 200, { available: state.executionAvailable });
    });

    await page.route("**/canvas/local-models/**", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      const path = url.pathname.replace("/canvas/local-models", "");
      let body;
      try { body = request.postDataJSON(); } catch { body = undefined; }
      state.calls.push({ path, method: request.method(), headers: request.headers(), body });

      if (path === "/catalog") {
        await json(route, 200, {
          models: state.models,
          context_limit: 1000000,
          contexts: [16384, 32768, 65536, 81920, 131072, 196608, 200000, 250000],
          default_context: 32768,
          default_alias: qwenAlias,
          downloads_supported: true,
        });
        return;
      }
      if (path === "/workspaces") {
        await json(route, 200, { workspaces: [
          { path: "/home/michael/AI/LocalLLM", label: "LocalLLM" },
          { path: "/home/michael/Code/Dealership-simulator", label: "Unity dealership simulator" },
          ...state.registeredWorkspaces.map((workspace) => ({ path: workspace.path, label: workspace.name })),
        ] });
        return;
      }
      if (path === "/properties") {
        const alias = url.searchParams.get("model")?.match(/^openhands-(.+?)-q/)?.[1];
        await json(route, 200, {
          context_limit: alias === llamaAlias ? 131072 : 250000,
          context_train: alias === llamaAlias ? 131072 : 200000,
          reasoning_effort_levels: alias === qwenAlias ? ["low", "medium", "high", "xhigh", "unsafe"] : [],
        });
        return;
      }
      if (path === "/active-context") {
        if (state.rejectContextUpdate) {
          await json(route, 502, { detail: "Could not update this conversation right now." });
          return;
        }
        state.activeContext = Number(body?.context);
        await json(route, 200, { applied: true, context: state.activeContext });
        return;
      }
      if (path === "/active-workspace") {
        if (state.rejectWorkspaceUpdate) {
          await json(route, 409, { detail: "Pause or finish the agent before changing this conversation’s workspace." });
          return;
        }
        state.activeWorkspace = body?.working_dir;
        await json(route, 200, { applied: true, working_dir: state.activeWorkspace });
        return;
      }
      if (path === "/download") {
        await json(route, 202, { status: "downloading" });
        return;
      }
      if (path === "/events") {
        const llama = state.models.find((model) => model.alias === llamaAlias);
        llama.quantizations[0].downloaded = true;
        llama.quantizations[0].routed = true;
        llama.quantizations[0].status = "loaded";
        await route.fallback();
        return;
      }
      await json(route, 404, { detail: `Unexpected test endpoint: ${path}` });
    });

    await page.route("**/api/workspaces", async (route) => {
      const request = route.request();
      let body;
      try { body = request.postDataJSON(); } catch { body = undefined; }
      state.calls.push({ path: "/api/workspaces", method: request.method(), body, headers: request.headers() });
      if (request.method() === "POST") {
        state.registeredWorkspaces.push(...(body?.workspaces || []));
      }
      await json(route, 200, { workspaces: state.registeredWorkspaces });
    });

    await page.route("**/api/conversations/**", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      const body = request.method() === "POST" ? request.postDataJSON() : undefined;
      state.calls.push({ path: url.pathname, method: request.method(), headers: request.headers(), body });
      if (state.failConversationRead) {
        await json(route, 503, { detail: "Conversation service is unavailable." });
        return;
      }
      if (request.method() === "POST" && url.pathname.endsWith("/switch_workspace")) {
        if (state.rejectWorkspaceUpdate) {
          await json(route, 409, { detail: "Pause or finish the agent before changing this conversation’s workspace." });
          return;
        }
        state.activeWorkspace = body?.working_dir;
        await json(route, 200, { success: true, working_dir: state.activeWorkspace });
        return;
      }
      await json(route, 200, {
        agent: { llm: { max_input_tokens: state.activeContext } },
        workspace: { working_dir: state.activeWorkspace },
      });
    });

    await page.goto("/canvas/");
    await use(state);
  },
});

test("mounts model controls in the composer and workspace beside execution mode", async ({ page, openHands }) => {
  const modelPicker = page.locator(".local-model-picker");
  const modelSummary = modelPicker.locator(":scope > summary");
  const contextPicker = page.locator(".local-context-picker");
  const effortPicker = page.locator(".local-effort-picker");
  const executionPicker = page.locator(".local-execution-picker");
  const workspacePicker = page.locator(".local-workspace-picker");

  await expect(modelSummary).toHaveText("Spawner: Qwen4 35B A3B Heretic (Q4_K_M)");
  await expect(contextPicker.locator("select")).toHaveValue("32768");
  await expect(effortPicker).toBeVisible();
  await expect(page.getByRole("button", { name: "Attach a file" })).toBeVisible();
  await expect(executionPicker.locator(":scope > summary")).toHaveText("Execution: My PC (WSL)");
  await expect(workspacePicker.locator(":scope > summary")).toHaveText("Workspace: LocalLLM");
  await expect(page.locator(".local-execution-dock .local-workspace-picker")).toHaveCount(1);
  await expect(page.locator('[data-testid="chat-input-actions"] .local-workspace-picker')).toHaveCount(0);
  await expect(page.locator("link[href='/canvas/local-execution-mode.css']")).toHaveCount(1);
  expect(openHands.calls.some((call) => call.path === "/properties" && call.headers["x-session-api-key"] === sessionKey)).toBe(true);

  await contextPicker.locator(":scope > summary").click();
  await contextPicker.locator("select").selectOption("65536");
  await expect(contextPicker.locator(":scope > summary")).toHaveText("Context: 65,536");
  await expect.poll(() => page.evaluate(() => document.cookie)).toContain("openhands_context=65536");

  await effortPicker.locator(":scope > summary").click();
  const effortSlider = effortPicker.getByLabel("Reasoning effort level");
  await effortSlider.evaluate((element) => {
    element.value = "2";
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await expect(effortPicker.locator("output")).toHaveText("Medium");
  await expect(effortPicker.locator(":scope > summary")).toHaveText("Effort: Medium");
  await expect.poll(() => page.evaluate(() => document.cookie)).toContain("openhands_effort=medium");
});

test("switches the active conversation workspace from the execution dock", async ({ page, openHands }) => {
  await page.goto(`/canvas/conversations/${conversationId}`);
  const workspacePicker = page.locator(".local-workspace-picker");
  const workspaceSelect = workspacePicker.locator("select");

  await expect(workspaceSelect).toHaveValue("/home/michael/AI/LocalLLM");
  await expect(workspacePicker.locator(":scope > summary")).toHaveText("Workspace: LocalLLM");
  await workspacePicker.locator(":scope > summary").click();
  await workspaceSelect.selectOption("/home/michael/Code/Dealership-simulator");

  await expect(workspacePicker).toContainText("This conversation now uses /home/michael/Code/Dealership-simulator.");
  await expect(workspacePicker.locator(":scope > summary")).toHaveText("Workspace: Unity dealership simulator");
  const update = openHands.calls.find((call) => call.path === "/active-workspace");
  expect(update).toMatchObject({
    method: "POST",
    body: { conversation_id: conversationId, working_dir: "/home/michael/Code/Dealership-simulator" },
  });
  expect(update.headers["x-session-api-key"]).toBe(sessionKey);
  await expect.poll(() => page.evaluate(() => document.cookie)).toContain("openhands_workspace=%2Fhome%2Fmichael%2FCode%2FDealership-simulator");
});

test("reports an active workspace switch failure and restores the current selection", async ({ page, openHands }) => {
  openHands.rejectWorkspaceUpdate = true;
  await page.goto(`/canvas/conversations/${conversationId}`);
  const workspacePicker = page.locator(".local-workspace-picker");
  const workspaceSelect = workspacePicker.locator("select");
  await expect(workspaceSelect).toHaveValue("/home/michael/AI/LocalLLM");
  await workspacePicker.locator(":scope > summary").click();
  await workspaceSelect.selectOption("/home/michael/Code/Dealership-simulator");

  await expect(workspacePicker).toContainText("Workspace was not changed: Pause or finish the agent before changing this conversation’s workspace.");
  await expect(workspaceSelect).toHaveValue("/home/michael/AI/LocalLLM");
});

test("opens OpenHands' native folder picker and switches the conversation to the selected folder", async ({ page, openHands }) => {
  await page.goto(`/canvas/conversations/${conversationId}`);
  const picker = page.locator(".local-workspace-picker");
  await picker.locator(":scope > summary").click();
  await picker.getByRole("button", { name: "Open folder…" }).click();

  const nativePicker = page.locator('[data-testid="folder-browser-modal"]');
  await expect(nativePicker).toBeVisible();
  await expect(page.locator('[data-testid="folder-browser-current-path"]')).toHaveText(
    "/home/michael/AI/LocalLLM/NewProject",
  );
  await page.getByRole("button", { name: "Add this directory" }).click();

  await expect(page).toHaveURL(new RegExp(`/canvas/conversations/${conversationId}$`));
  await expect(picker.locator(":scope > summary")).toHaveText("Workspace: NewProject");
  await expect(picker).toContainText("This conversation now uses /home/michael/AI/LocalLLM/NewProject.");
  const addRequest = openHands.calls.find((call) => call.path === "/api/workspaces" && call.method === "POST");
  expect(addRequest.body.workspaces[0]).toMatchObject({
    name: "NewProject",
    path: "/home/michael/AI/LocalLLM/NewProject",
  });
  const update = openHands.calls.find((call) => call.path === "/active-workspace");
  expect(update.body).toMatchObject({
    conversation_id: conversationId,
    working_dir: "/home/michael/AI/LocalLLM/NewProject",
  });
});

test("switches models, constrains context choices, and preserves routed quantization rules", async ({ page, openHands }) => {
  const picker = page.locator(".local-model-picker");
  await expect(picker.locator("summary").first()).toContainText("Qwen4");
  await picker.locator("summary").first().click();
  await picker.locator(".local-model-family > summary").filter({ hasText: "Llama" }).click();
  const llamaRow = picker.locator(".local-model-row").filter({ hasText: "Llama 3.1 8B" });
  await llamaRow.locator("summary").click();
  await llamaRow.getByRole("button", { name: "Q4_K_M", exact: false }).click();

  await expect(picker.locator("summary").first()).toHaveText("Spawner: Llama 3.1 8B (Q4_K_M)");
  await expect(page.locator(".local-effort-picker")).toBeHidden();
  await expect(page.locator(".local-context-picker select option").last()).toHaveAttribute("value", "131072");
  await expect.poll(() => page.evaluate(() => document.cookie)).toContain(`openhands_model=${llamaAlias}`);

  await picker.locator(".local-model-family > summary").filter({ hasText: "Qwen" }).click();
  const qwenRow = picker.locator(".local-model-row").filter({ hasText: "Qwen4" });
  await qwenRow.locator("summary").click();
  const unrouted = qwenRow.getByRole("button", { name: "Q5_K_M · ready" });
  await expect(unrouted).toBeDisabled();
  await expect(unrouted).toHaveAttribute("title", /downloaded but not routed/);
  await picker.locator(".local-model-family > summary").filter({ hasText: "Nemotron" }).click();
  const setupOnly = picker.locator(".local-model-row").filter({ hasText: "Nemotron Mini" });
  await setupOnly.locator("summary").click();
  await expect(setupOnly.getByRole("button", { name: "Use setup.sh" })).toBeDisabled();
  await expect(setupOnly).toContainText("Install with setup.sh or start.sh");
});

test("downloads a model, reports progress, refreshes the catalog, and enables the routed model", async ({ page, openHands }) => {
  const picker = page.locator(".local-model-picker");
  await expect(picker.locator("summary").first()).toContainText("Qwen4");
  await picker.locator("summary").first().click();
  await picker.locator(".local-model-family > summary").filter({ hasText: "Llama" }).click();
  const llamaRow = picker.locator(".local-model-row").filter({ hasText: "Llama 3.1 8B" });
  await llamaRow.locator("summary").click();
  await llamaRow.getByRole("button", { name: "Download", exact: true }).click();

  await expect(llamaRow).toContainText("Downloading 75%");
  const downloadCall = openHands.calls.find((call) => call.path === "/download");
  expect(downloadCall).toMatchObject({ method: "POST", body: { alias: llamaAlias, quant: "Q4_K_M", context: 16384 } });
  expect(downloadCall.headers["x-session-api-key"]).toBe(sessionKey);

  const refreshedLlama = picker.locator(".local-model-row").filter({ hasText: "Llama 3.1 8B" });
  await expect(refreshedLlama.locator(".local-model-download")).toHaveText("Ready");
  await picker.locator(".local-model-family > summary").filter({ hasText: "Llama" }).click();
  await refreshedLlama.locator("summary").click();
  await expect(refreshedLlama.getByRole("button", { name: "Q4_K_M · ready" })).toBeEnabled();
  await expect(refreshedLlama.getByRole("button", { name: "Ready", exact: true })).toBeDisabled();
  await refreshedLlama.getByRole("button", { name: "Q4_K_M · ready" }).click();
  await expect(picker.locator("summary").first()).toHaveText("Spawner: Llama 3.1 8B (Q4_K_M)");
});

test("reads and changes context for the active conversation using its session key", async ({ page, openHands }) => {
  await page.goto(`/canvas/conversations/${conversationId}`);
  const contextPicker = page.locator(".local-context-picker");
  const contextSelect = contextPicker.locator("select");

  await expect(contextPicker.locator("summary").first()).toHaveAttribute("aria-label", "Context window for this conversation");
  await expect(contextSelect).toHaveValue("81920");
  await expect(contextPicker).toContainText("This conversation currently uses 81,920 tokens.");
  await contextPicker.locator("summary").first().click();
  await contextSelect.selectOption("131072");

  await expect(contextPicker).toContainText("This conversation is set to 131,072 tokens.");
  const update = openHands.calls.find((call) => call.path === "/active-context");
  expect(update).toMatchObject({ method: "POST", body: { conversation_id: conversationId, context: 131072 } });
  expect(update.headers["x-session-api-key"]).toBe(sessionKey);
  await expect.poll(() => page.evaluate(() => document.cookie)).toContain("openhands_context=131072");
});

test("keeps the selected value and reports backend context update failures", async ({ page, openHands }) => {
  openHands.rejectContextUpdate = true;
  await page.goto(`/canvas/conversations/${conversationId}`);
  const contextPicker = page.locator(".local-context-picker");
  const contextSelect = contextPicker.locator("select");
  await expect(contextSelect).toHaveValue("81920");
  await contextPicker.locator("summary").first().click();
  await contextSelect.selectOption("131072");

  await expect(contextPicker).toContainText("Saved for new conversations; this conversation was not updated: Could not update this conversation right now.");
  await expect(contextSelect).toHaveValue("131072");
});

test("surfaces conversation context read errors without breaking the composer", async ({ page, openHands }) => {
  openHands.failConversationRead = true;
  await page.goto(`/canvas/conversations/${conversationId}`);
  const contextPicker = page.locator(".local-context-picker");

  await expect(contextPicker).toContainText("Could not read this conversation’s context: Conversation service is unavailable.");
  await expect(page.getByRole("textbox", { name: "Message" })).toBeVisible();
});

test("persists execution-mode choices, supports Escape, and reports an unavailable WSL terminal", async ({ page, openHands }) => {
  const picker = page.locator(".local-execution-picker");
  const summary = picker.locator(":scope > summary");
  await summary.click();
  await expect(picker.getByRole("button", { name: "My PC (WSL)" })).toBeEnabled();
  await picker.getByRole("button", { name: "Docker" }).click();
  await expect(summary).toHaveText("Execution: Docker");
  await expect.poll(() => page.evaluate(() => document.cookie)).toContain("openhands_terminal=docker");

  await summary.click();
  await picker.getByRole("button", { name: "My PC (WSL)" }).click();
  await expect(summary).toHaveText("Execution: My PC (WSL)");
  await expect.poll(() => page.evaluate(() => document.cookie)).not.toContain("openhands_terminal=docker");

  await summary.click();
  await page.keyboard.press("Escape");
  await expect(picker).not.toHaveAttribute("open", "");
  await expect(summary).toBeFocused();

  openHands.executionAvailable = false;
  await summary.click();
  await expect(picker.getByRole("button", { name: "My PC (WSL)" })).toBeDisabled();
  await expect(picker).toContainText("WSL terminal unavailable.");
  await expect(picker.getByRole("button", { name: "Docker" })).toBeEnabled();
});

test("closes popovers on outside clicks and remounts controls when OpenHands replaces composer actions", async ({ page, openHands }) => {
  const modelPicker = page.locator(".local-model-picker");
  const contextPicker = page.locator(".local-context-picker");
  await modelPicker.locator("summary").first().click();
  await expect(modelPicker).toHaveAttribute("open", "");
  await contextPicker.locator("summary").first().click();
  await expect(contextPicker).toHaveAttribute("open", "");
  await expect(modelPicker).not.toHaveAttribute("open", "");
  await page.locator("textarea").click();
  await expect(modelPicker).not.toHaveAttribute("open", "");
  await expect(contextPicker).not.toHaveAttribute("open", "");

  await page.evaluate(() => window.replaceChatActions());
  await expect(page.locator('[data-testid="chat-input-actions"] .local-model-picker')).toHaveCount(1);
  await expect(page.locator('[data-testid="chat-input-actions"] .local-context-picker')).toHaveCount(1);
  await expect(page.locator('[data-testid="chat-input-actions"] .local-effort-picker')).toHaveCount(1);
});

test("falls back from a saved model that is no longer downloaded and routed", async ({ page, openHands }) => {
  await page.context().addCookies([
    { name: "openhands_model", value: llamaAlias, url: "http://127.0.0.1:4179" },
    { name: "openhands_quant", value: "Q4_K_M", url: "http://127.0.0.1:4179" },
  ]);
  await page.reload();

  await expect(page.locator(".local-model-picker summary").first()).toHaveText("Spawner: Qwen4 35B A3B Heretic (Q4_K_M)");
});

test("keeps the model menu within a narrow mobile viewport", async ({ page, openHands }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const picker = page.locator(".local-model-picker");
  await picker.locator("summary").first().click();
  const menu = page.locator(".local-model-menu");
  await expect(menu).toBeVisible();

  const bounds = await menu.boundingBox();
  expect(bounds).not.toBeNull();
  expect(bounds.x).toBeGreaterThanOrEqual(0);
  expect(bounds.x + bounds.width).toBeLessThanOrEqual(390);
});
