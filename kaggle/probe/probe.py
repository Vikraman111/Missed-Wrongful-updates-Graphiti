import subprocess, sys, platform, os, shutil
def sh(c):
    try: return subprocess.run(c, shell=True, capture_output=True, text=True, timeout=120).stdout.strip()
    except Exception as e: return f'ERR {e}'
print('python', sys.version)
print(sh('cat /etc/os-release | head -2'))
print('glibc', platform.libc_ver())
print(sh('ldd --version | head -1'))
print(sh('nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv'))
print('cpus', os.cpu_count(), sh('free -g | head -2'))
print('disk', sh('df -h /kaggle/working | tail -1'))
print('internet', sh('curl -s -o /dev/null -w "%{http_code}" https://ollama.com'))
print('apt redis candidate', sh('apt-cache policy redis-server 2>/dev/null | head -3'))
print('docker', shutil.which('docker'), 'uv', shutil.which('uv'), 'sudo', shutil.which('sudo'), 'whoami', sh('whoami'))
print('datasets', os.listdir('/kaggle/input') if os.path.exists('/kaggle/input') else None)
