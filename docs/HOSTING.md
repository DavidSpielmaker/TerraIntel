# Run it on a Raspberry Pi or a small server

A laptop that is asleep at 07:00 misses its run. A small computer that is always on does not. This guide sets one up, moves your data to it, and lets you read the dashboard from your other devices.

It works on any Linux with systemd and Python 3.11 or newer, such as Raspberry Pi OS, Debian 12 or later, and Ubuntu 24.04 or later. Claude does the heavy work on its own servers, so the computer can be small: 1 GB of memory is enough, and the data grows slowly.

## 1. Get the computer ready

### Raspberry Pi

1. Write **Raspberry Pi OS Lite (64-bit)** to the card with [Raspberry Pi Imager](https://www.raspberrypi.com/software/). In its settings, choose a hostname such as `news`, a user name, your time zone and your Wi-Fi, and turn on SSH.
2. Start the Pi, then connect to it from your computer:

```bash
ssh YOU@news.local
```

### Google Cloud's free server

Google's [free tier](https://docs.cloud.google.com/free/docs/free-cloud-features) includes one small server a month. It needs a payment card. Create a VM with exactly these choices, because others cost money:

| Setting | Choose |
|---|---|
| Region | `us-west1`, `us-central1` or `us-east1` |
| Machine type | `e2-micro` |
| Boot disk | Debian, **Standard** persistent disk, 30 GB or less |
| Firewall | Leave HTTP and HTTPS off |

Set a budget alert as well. Some people report a charge of a few dollars a month for the server's public address. Connect with the **SSH** button next to the VM.

A run and the dashboard together need around 550 MB, which is close to all this server has free. Give it some disk to fall back on:

```bash
sudo fallocate -l 1G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo "/swapfile none swap sw 0 0" | sudo tee -a /etc/fstab
```

Servers usually run on UTC. Set your own time zone, or the run happens at 07:00 UTC:

```bash
sudo timedatectl set-timezone America/New_York
```

## 2. Install

On the new computer:

```bash
sudo apt update && sudo apt install -y git python3-venv
git clone https://github.com/DavidSpielmaker/TerraIntel.git
cd TerraIntel && ./install.sh
```

If `terraintel` is not found afterwards, log out and in again.

## 3. Move your data, or start fresh

**To bring everything along**, do this before the first run on the new computer. On the old computer, save a copy with your API keys in it, send it over, and delete the copy:

```bash
terraintel backup ~/terraintel-move --keys
scp -r ~/terraintel-move YOU@news.local:
rm -r ~/terraintel-move
```

On the new computer, read it in and delete it there too:

```bash
terraintel import ~/terraintel-move
rm -r ~/terraintel-move
```

Then turn the daily run off on the old computer, or both will read the news and you pay Claude twice:

```bash
terraintel schedule off
```

**To start fresh**, add your keys on the new computer with `terraintel key anthropic`, and the same for any other source.

## 4. Turn it on

```bash
terraintel run
terraintel schedule on
terraintel web --background
```

The first command checks that everything works. The other two keep the daily run and the dashboard going, also after a restart. If either prints a `sudo loginctl` command, run that once, or both stop when you log out. A run that was missed because the power was off starts when the computer is back.

## 5. Read it from your other devices

The dashboard has no password, so it only answers on the computer it runs on. **Never open its port to the internet.** Use one of these private ways instead.

**From one computer, with nothing to install.** Run this and leave it open, then go to http://127.0.0.1:5050:

```bash
ssh -N -L 5050:127.0.0.1:5050 YOU@news.local
```

**From your phone and anywhere else, with [Tailscale](https://tailscale.com/).** It is a private network between your own devices.

1. Install Tailscale on the new computer and on the devices you read on, and sign in to the same account on each.
2. On the new computer, share the dashboard inside that network. The first time, it asks you to turn on HTTPS:

```bash
sudo tailscale serve --bg 5050
```

3. It prints an address such as `https://news.example.ts.net`. Tell the dashboard to answer to that name:

```bash
terraintel web --background --name news.example.ts.net
```

Everyone in your Tailscale network can then read the dashboard and change its settings. Do not use `tailscale funnel`, which publishes to the whole internet.

## Look after it

| To do this | Run |
|---|---|
| See the last run and its problems | `terraintel status` |
| Update to the newest version | `git pull && ./install.sh`, in the `TerraIntel` folder |
| Save a copy to another disk | `terraintel backup /mnt/disk/terraintel --replace` |
| Turn the dashboard off | `terraintel web --stop` |
| See why the dashboard stopped | `journalctl --user -u terraintel-web -n 20` |

A server has no screen for notifications. Create alerts with `--via email`, `slack`, `discord` or `webhook` instead.

Some news sites refuse visitors from cloud servers, so a cloud server may get fewer full articles than a computer at home. `terraintel status` lists what failed.
