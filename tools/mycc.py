"""Build a MyCPU RAM program from the supported C subset and optionally run it."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import re
import shutil
from upload import LIMIT

ROOT = Path(__file__).resolve().parents[1]
COMPILER = ROOT / 'MyCCompiler'
ASM = ROOT / 'opCodeAssembler'


# The C# Dev Kit extension adds its own build step to VS Code terminals. That
# step needs a newer .NET than this project, so builds here leave it out.
IDE_BUILD = {'CUSTOMAFTERMICROSOFTCOMMONTARGETS', 'CUSTOMAFTERMICROSOFTCOMMONCROSSTARGETINGTARGETS',
             'ENABLEPROJECTDATAONBUILD', 'ENABLEPROJECTDATAINPROJECTFOLDER'}


def command(*args):
    env = {k: v for k, v in os.environ.items() if k.upper() not in IDE_BUILD}
    result = subprocess.run(args, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors='replace')
    if result.returncode:
        raise RuntimeError(result.stdout.strip() or f'{args[0]} exited with {result.returncode}')
    return result.stdout


def build_tools():
    command('dotnet','build',COMPILER/'MyCCompiler.csproj','-c','Release','-p:NuGetAudit=false')
    command('dotnet','build',ASM/'Assembler.csproj','-c','Release','--no-restore',
            r'-p:FrameworkPathOverride=C:\Windows\Microsoft.NET\Framework\v4.0.30319')


def array_start(asm_text):
    return int(re.search(r'^; Arrays start at 0x(\w+)', asm_text, re.M)[1], 16)


def memory_usage(size, arrays):
    """Program from $0400 up, arrays and large locals down from $6FFF, alignment gaps included."""
    reserved = 0x400+LIMIT-arrays
    used = size+reserved
    return (f'Total memory: {used} of {LIMIT} bytes ({100*used/LIMIT:.1f} %), '
            f'program {size}, data {reserved} from ${arrays:04X}, {LIMIT-used} bytes free')


def compile_ram(source, out):
    # A fresh directory prevents a failed assembler from launching a stale binary.
    with TemporaryDirectory(dir=COMPILER/'bin') as folder:
        work = Path(folder)
        base = source.stem
        asm = work/(base+'.asm')
        command('dotnet',COMPILER/'bin/Release/net8.0/MyCCompiler.dll','--ram',source,asm)
        try: log = command(ASM/'bin/Release/Assembler.exe',asm,'--ram','--no-pause','--output',work)
        except RuntimeError as error: log = str(error)
        binary = work/(base+'.bin')
        errors = [line for line in log.splitlines() if 'ERROR' in line]
        extra = {line.split('address ')[1].split()[0] for line in errors if 'outside EEPROM range' in line}
        if extra and all('outside EEPROM range' in line for line in errors):
            raise ValueError(f'Program {len(extra)} bytes too large, limit is {LIMIT} with its arrays')
        if not binary.exists() or any(f'Number of errors in Pass {p} = 0' not in log for p in (1,2)):
            raise RuntimeError(log)
        data = binary.read_bytes()
        arrays = array_start(asm.read_text())
        if 0x400+len(data) > arrays:
            raise ValueError(f'Program {0x400+len(data)-arrays} bytes too large: it has {len(data)} bytes '
                             f'and the arrays start at ${arrays:04X}')
        with open(work/(base+'.lst'), 'a') as listing:
            listing.write(memory_usage(len(data), arrays)+'\n')
        out.mkdir(parents=True, exist_ok=True)
        for ext in ('.asm','.lst','.bin'):
            shutil.copyfile(work/(base+ext),out/(base+ext))
        return data


def run(data, port_name, timeout):
    import serial
    from upload import upload
    with serial.Serial(None,19200,timeout=timeout,write_timeout=3) as port:
        port.port=port_name
        port.dtr=port.rts=False
        port.open()
        port.reset_input_buffer()
        upload(port,data)
        # The loader has no end marker. Stop listening after a quiet interval.
        while chunk := port.read(port.in_waiting or 1):
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--out',type=Path,default=COMPILER/'bin/ram')
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--port',default='COM4')
    parser.add_argument('--idle',type=float,default=1.5,help='seconds of serial silence before closing')
    args=parser.parse_args()
    if args.idle<=0: parser.error('Use a positive idle timeout')
    try:
        build_tools()
        image=compile_ram(args.source.resolve(),args.out.resolve())
        print(f'{args.source.stem}.bin   {len(image)} bytes at $0400   {args.out}',file=sys.stderr)
        asm_text=(args.out/(args.source.stem+'.asm')).read_text()
        print(memory_usage(len(image),array_start(asm_text)),file=sys.stderr)
        if args.run: run(image,args.port,args.idle)
    except (RuntimeError,OSError,ValueError) as err:
        parser.exit(1,str(err)+'\n')
