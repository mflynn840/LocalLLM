"""Version-checked, idempotent patches for the Canvas launch boundary."""
WRAPPER = '''
def launch_source(request, stores, cipher):
    from .local_execution import apply_launch_overrides
    return apply_launch_overrides(_launch_source(request, stores, cipher), request)

'''


def patch_launch_source(source):
    if 'from .local_execution import apply_launch_overrides' in source:
        return source
    if 'from .local_execution import apply_terminal_mode' in source:
        return source.replace('from .local_execution import apply_terminal_mode',
                              'from .local_execution import apply_launch_overrides').replace(
                                  'return apply_terminal_mode(', 'return apply_launch_overrides(')
    if 'def launch_source(' not in source or '\ndef request_secrets(' not in source or 'def _launch_source(' in source:
        raise ValueError('Unsupported OpenHands launch.py layout')
    source = source.replace('def launch_source(', 'def _launch_source(', 1)
    return source.replace('\ndef request_secrets(', '\n' + WRAPPER + 'def request_secrets(', 1)


def patch_entrypoint(source):
    # The stock executable is frozen and ignores changes to site-packages.
    # Run the installed, version-pinned Python server that the hook patches.
    before = '  openhands-agent-server --port "$AGENT_SERVER_PORT"'
    after = '  python -m openhands.agent_server --port "$AGENT_SERVER_PORT"'
    if after in source:
        return source
    if source.count(before) != 1:
        raise ValueError('Unsupported Canvas agent-server entrypoint layout')
    return source.replace(before, after, 1)
