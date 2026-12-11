param(
    [Parameter(Mandatory)][string]$VmDirectory,
    [Parameter(Mandatory)][string]$Iso,
    [switch]$Headless
)
$ErrorActionPreference = 'Stop'
$media = (Resolve-Path -LiteralPath $Iso).Path
Push-Location -LiteralPath $VmDirectory
try {
    $display = if ($Headless) { 'none' } else { 'sdl,gl=off' }
    $vmArgs = @(
        '-name', 'Salmon Candidate QA', '-accel', 'whpx', '-machine', 'q35', '-cpu', 'EPYC-Rome',
        '-smp', '8,sockets=1,cores=8,threads=1', '-m', '12288', '-nic', 'none', '-no-reboot', '-vga', 'std',
        '-rtc', 'base=localtime',
        '-drive', 'if=pflash,format=raw,unit=0,readonly=on,file=qemu/share/edk2-x86_64-code.fd',
        '-drive', 'if=pflash,format=raw,unit=1,file=uefi-vars.fd',
        '-drive', 'if=none,id=win,format=qcow2,file=windows.qcow2',
        '-device', 'ide-hd,bus=ide.0,drive=win,bootindex=1',
        '-drive', "if=none,id=check,media=cdrom,format=raw,readonly=on,file=$media",
        '-device', 'ide-cd,bus=ide.1,drive=check', '-device', 'qemu-xhci', '-device', 'usb-tablet',
        '-drive', 'if=none,id=result,format=raw,file=results.img',
        '-device', 'usb-storage,drive=result,removable=on',
        '-serial', 'file:guest-candidate.log', '-display', $display
    )
    & './qemu/qemu-system-x86_64.exe' @vmArgs
    exit $LASTEXITCODE
} finally { Pop-Location }
