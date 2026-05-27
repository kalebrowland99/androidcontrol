# Android Farm STF

This project runs [DeviceFarmer STF](https://github.com/DeviceFarmer/stf) for a 3CFarmBox on macOS.

The macOS setup is slightly different from the upstream Linux compose file: Docker runs STF and RethinkDB, while ADB runs directly on the Mac so it can see USB devices attached through the 3CFarmBox.

## Prerequisites

- Docker Desktop for Mac with the `docker compose` plugin
- Android platform-tools with `adb` in `PATH`
- 3CFarmBox connected to this Mac by USB
- USB debugging enabled and authorized on each Android device

STF can run on macOS for local and private-LAN use, but Linux is a better target for a long-running production farm because ADB is more reliable with USB hubs there.

## Configure

Copy the example environment file and set this Mac's LAN IP address:

```sh
cp .env.example .env
ipconfig getifaddr en0
```

Set `STF_PUBLIC_IP` in `.env` to the IP returned by `ipconfig`. If Ethernet is your active interface, use `ipconfig getifaddr en1` or check System Settings for the active LAN address.

The STF web UI will be available at:

```text
http://<STF_PUBLIC_IP>:7100
```

## Start ADB

Start ADB on the Mac before starting STF:

```sh
./scripts/start-adb-server.sh
```

The script restarts ADB with `-a` so Docker containers can reach it through `host.docker.internal:5037`. This exposes ADB on the network interface, so only use this on a trusted private LAN.

If devices are missing from the output, check that each phone has USB debugging enabled and has accepted the Mac's ADB authorization prompt.

## Start STF

If `docker` is not found in a new terminal, add Docker Desktop's bundled CLI to your shell path:

```sh
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
```

Start the Docker stack:

```sh
docker compose up -d
```

Follow logs during the first startup:

```sh
docker compose logs -f stf
```

Open `http://<STF_PUBLIC_IP>:7100`, choose mock login, and enter any trusted name/email for private LAN use.

## Verify Devices

Check native ADB first:

```sh
adb devices -l
```

Then check STF:

```sh
docker compose ps
docker compose logs --tail=100 stf
```

Devices that appear in `adb devices -l` should appear in STF after the provider starts. New devices may require unlocking the device and accepting the USB debugging prompt.

## Group Gesture Mirror

The main STF control page now includes a `Batch Control` tab to the left of `Dashboard`.

Open any device in STF, click `Batch Control`, and you will see all connected phones mirrored in a grid. Gesture on any mirrored phone. With `Batch Control` enabled, the gesture is broadcast to every phone. Toggle to `Single Control` to send actions only to the selected phone.

The tab uses STF's existing minicap WebSocket streams for live phone views, plus a local backend at port `7210` for batch ADB input. The backend is started automatically by `Start STF.command` and `start.sh`.

Use `Hide Phones` when you only need the big STF phone view. This closes the batch grid streams so they do not compete with the main stream. Use `Lock Portrait` if devices rotate sideways; in Batch Control it applies to all phones, and in Single Control it applies only to the selected phone.

You can also open the batch-control panel directly:

```sh
./scripts/group-control-server.py
```

Keep every phone on the same screen before using batch control. It works best when all target phones use the same resolution and orientation.

These Samsung devices do not expose the physical touchscreen in `adb shell getevent -lp`, so this browser-based control panel is the reliable option unless the devices are rooted or expose touch events through ADB.

## Troubleshooting

If STF starts but no devices appear, restart native ADB and the STF container:

```sh
./scripts/start-adb-server.sh
docker compose restart stf
```

If a device is `unauthorized`, unlock it, accept the USB debugging prompt, and rerun:

```sh
adb devices -l
```

If the web UI is reachable from the Mac but not another LAN device, confirm:

- `STF_PUBLIC_IP` is the Mac's active LAN IP.
- macOS firewall allows Docker/Desktop networking.
- Ports `7100`, `7110`, and `7400-7500` are not blocked.

To stop the stack:

```sh
docker compose down
```

To remove STF database state as well:

```sh
docker compose down -v
```
