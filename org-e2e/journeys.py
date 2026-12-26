#!/usr/bin/env python3
"""Product journeys; --systemd is only for an allocated disposable Linux guest."""
import argparse
import json
import os
from pathlib import Path
import queue
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time


def run(*args, **kw):
    return subprocess.run(args, check=True, text=True, capture_output=True, timeout=15, **kw).stdout


def eventually(check):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(.05)
    raise AssertionError('journey condition did not become true')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--systemd', action='store_true')
    parser.add_argument('--select', choices=['all', 'core', 'attention'], default='all')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    children = []
    installed = []
    service_started = False
    with tempfile.TemporaryDirectory(prefix='agentd-journey-') as folder:
        work = Path(folder)
        env = dict(os.environ, PATH=str(root / 'target/debug') + ':' + os.environ['PATH'])
        for variable, name in [('HOME', 'home'), ('XDG_RUNTIME_DIR', 'runtime'), ('XDG_STATE_HOME', 'state')]:
            path = work / name
            path.mkdir(mode=0o700)
            env[variable] = str(path)
        runtime = Path(env['XDG_RUNTIME_DIR'])
        binary = str(root / 'target/debug/agentd')

        def start(*command, **kwargs):
            child = subprocess.Popen(command, env=env, start_new_session=True,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
            children.append(child)
            return child

        def stop(child):
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            child.wait(timeout=10)
            if child in children:
                children.remove(child)

        def cli(*command):
            return run(binary, *command, env=env)

        def snapshot():
            return json.loads(cli('list', '--json'))

        try:
            if args.systemd:
                # The shared allocator supplies the disposable account and user manager.
                runtime = Path(os.environ['XDG_RUNTIME_DIR'])
                env['XDG_RUNTIME_DIR'] = str(runtime)
                env.pop('XDG_STATE_HOME')
                env['HOME'] = os.environ['HOME']
                for source, destination in [
                    (root / 'target/debug/agentd', Path.home() / '.local/bin/agentd'),
                    (root / 'packaging/systemd/agentd.service', Path.home() / '.config/systemd/user/agentd.service'),
                ]:
                    if destination.exists():
                        raise RuntimeError('systemd journey requires a fresh allocated account')
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(source.read_bytes())
                    destination.chmod(source.stat().st_mode & 0o777)
                    installed.append(destination)
                binary = str(Path.home() / '.local/bin/agentd')
                env['PATH'] = str(Path.home() / '.local/bin') + ':' + env['PATH']
                run('systemctl', '--user', 'daemon-reload')
                run('systemctl', '--user', 'start', 'agentd.service')
                service_started = True
                daemon = None
            else:
                daemon = start(binary, 'daemon')
            sock = runtime / 'agentd.sock'
            eventually(sock.exists)
            assert stat.S_IMODE(sock.stat().st_mode) == 0o600
            # Set the kernel comm explicitly: a utility invoked via a symlink
            # may reset its own name. Discovery uses comm, not argv or a path.
            process = start(sys.executable, str(root / 'tests/fixtures/named-process.py'),
                            'codex', '300', cwd=work)
            eventually(lambda: Path(f'/proc/{process.pid}/comm').read_text().strip() == 'codex')
            def record():
                return next((a for a in snapshot()['agents'] if a['id']['pid'] == process.pid), None)
            assert eventually(record)['activity']['state'] == 'unknown'
            duplicate = subprocess.run([binary, 'daemon'], env=env, capture_output=True, timeout=5)
            assert duplicate.returncode != 0
            assert record()
            if args.select in ('all', 'core'):
                frames = queue.Queue()
                watch = subprocess.Popen([binary, 'watch', '--json'], env=env,
                                         start_new_session=True, stdout=subprocess.PIPE)
                children.append(watch)
                def read_watch():
                    for line in watch.stdout:
                        frames.put(json.loads(line))
                threading.Thread(target=read_watch, daemon=True).start()
                initial = frames.get(timeout=5)
                assert initial['type'] == 'snapshot'
                def watched(predicate):
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        frame = frames.get(timeout=max(.01, deadline - time.monotonic()))
                        assert frame['type'] == 'snapshot'
                        if any(a['id']['pid'] == process.pid and predicate(a)
                               for a in frame['agents']):
                            assert frame['revision'] > initial['revision']
                            return frame
                    raise AssertionError('watch did not report the requested change')
                assert cli('activity', '--pid', str(process.pid), '--state', 'active') == ''
                watched(lambda a: a['activity']['state'] == 'active')
                eventually(lambda: record()['activity']['state'] == 'active')
                assert cli('name', '--pid', str(process.pid), 'Journey agent') == ''
                watched(lambda a: a['name'] == 'Journey agent')
                assert record()['name'] == 'Journey agent'
                stop(watch)
                if args.systemd:
                    run('systemctl', '--user', 'restart', 'agentd.service')
                else:
                    stop(daemon)
                    assert not sock.exists()
                    daemon = start(binary, 'daemon')
                eventually(sock.exists)
                assert eventually(record)['name'] == 'Journey agent'
                assert record()['activity']['state'] == 'unknown'
                cli('name', '--pid', str(process.pid), '--clear')
                assert record()['name'] is None
                print('PASS core: procfs/list/watch/activity/name/restart/single socket', flush=True)
            if args.select in ('all', 'attention'):
                attention = runtime / 'attention'
                attention.mkdir(mode=0o700)
                with socket.socket(socket.AF_UNIX) as listener:
                    listener.bind(str(attention / 'attention.sock'))
                    listener.listen()
                    listener.settimeout(8)
                    cli('activity', '--pid', str(process.pid), '--state', 'needs_attention')
                    bridge = start(str(root / 'target/debug/agentd-attention'))
                    connection, _ = listener.accept()
                    with connection:
                        connection.settimeout(8)
                        stream = connection.makefile('rwb', buffering=0)
                        def receive():
                            frame = json.loads(stream.readline())
                            assert frame['v'] == 1
                            stream.write((json.dumps({'v': 1, 'type': 'ok', 'ref': frame['ref']}) + '\n').encode())
                            return frame
                        post = receive()
                        assert post['type'] == 'message' and 'body' not in post
                        assert post['message_id'].startswith('needs_attention@')
                        subscribe = receive()
                        assert subscribe['type'] == 'subscribe' and subscribe['sender_ids'] == []
                        # A real peer includes the post it just accepted in its
                        # open-message snapshot; an empty list means it is closed.
                        stream.write((json.dumps({'v': 1, 'type': 'snapshot',
                                                  'messages': [{'message': post}]}) + '\n').encode())
                        cli('activity', '--pid', str(process.pid), '--state', 'idle')
                        clear = receive()
                        assert clear['type'] == 'lifecycle' and clear['state'] == 'cleared'
                        assert clear['sender_id'] == post['sender_id']
                        assert clear['message_id'] == post['message_id']
                    stop(bridge)
                assert record()['activity']['state'] == 'idle'
                print('PASS attention: real watch/peer post/subscribe/clear/core independence', flush=True)
            stop(process)
            eventually(lambda: record() is None)
            if args.systemd:
                run('systemctl', '--user', 'stop', 'agentd.service')
                service_started = False
            else:
                stop(daemon)
            assert not sock.exists()
            print('PASS teardown: removal and socket cleanup', flush=True)
        finally:
            for child in reversed(children[:]):
                stop(child)
            if service_started:
                run('systemctl', '--user', 'stop', 'agentd.service')
            for path in reversed(installed):
                path.unlink()
            if installed:
                run('systemctl', '--user', 'daemon-reload')


if __name__ == '__main__':
    main()
