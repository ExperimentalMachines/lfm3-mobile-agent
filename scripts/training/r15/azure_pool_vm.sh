#!/bin/bash
# Round 15: provision one Azure pool host (Standard_D4s_v5, nested KVM, 4 vCPU = the free-credit limit per region):
# VM + NSG (SSH only from this Mac and the Colab serving VM) -> Android SDK/emulator/x86 image + Python -> code + APKs ->
# ma-pool AVD + pool_base snapshot (eval/pool/setup_pool_avd.py) -> tunnel to the model servers through EC2 (restricted
# key; EC2 security group gets this VM's /32) -> spot check of 3 exact checkers. Idempotent per step where cheap.
# Usage: bash scripts/training/r15/azure_pool_vm.sh <region> <vm_name> [size, default Standard_D4s_v5]
set -u
cd "$(dirname "$0")/../../.."
[ -f logs/r15_cloud.env ] && . logs/r15_cloud.env  # EC2_IP, EC2_SG (gitignored)
R=$1; N=$2; SIZE=${3:-Standard_D4s_v5}; G=lfm3-r15-$R; AK=$HOME/.ssh/ma_pool_azure; EC2=${EC2_IP:?set in logs/r15_cloud.env}; K=$HOME/.ssh/ma_pool_aws.pem
log() { echo "[$(date +%T)] $N: $*"; }
MYIP=$(curl -s --max-time 10 https://checkip.amazonaws.com | tr -d '\n'); CIP=$(cat /tmp/r15_colab_ip)
az group create -n $G -l $R --tags Project=lfm3-r15 -o none 2>/dev/null
az network nsg create -g $G -n ma-pool-nsg -o none 2>/dev/null
az network nsg rule create -g $G --nsg-name ma-pool-nsg -n ssh-mac-colab --priority 100 --access Allow --protocol Tcp \
  --direction Inbound --destination-port-ranges 22 --source-address-prefixes $MYIP/32 $CIP/32 -o none 2>/dev/null
IP=$(az vm create -g $G -n $N --image Ubuntu2404 --size $SIZE --admin-username azureuser --ssh-key-values $AK.pub \
  --nsg ma-pool-nsg --public-ip-sku Standard --security-type Standard --os-disk-size-gb 100 --storage-sku StandardSSD_LRS \
  --tags Project=lfm3-r15 --query publicIpAddress -o tsv 2>/tmp/az_$N.err)
[ -z "$IP" ] && { log "VM create failed: $(grep -i error /tmp/az_$N.err | head -2)"; exit 1; }
log "VM up at $IP"
S() { ssh -i $AK -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 "azureuser@${IP}" "$@" < /dev/null; }
for i in $(seq 1 30); do S true 2>/dev/null && break; sleep 5; done
scp -q -i $AK /tmp/r15_vm_setup.sh "azureuser@${IP}:setup.sh" && S 'bash setup.sh > setup.log 2>&1; tail -1 setup.log' | sed "s/^/  /"
rsync -az -e "ssh -i $AK" --relative eval/pool eval/androidworld/lfm_agent.py eval/androidworld/app_resolver.py \
  eval/androidworld/maiui_agent.py eval/androidworld/maiui_ref train/agent_format.py train/agent_guards.py train/screen_change.py \
  data/pool_apks scripts/training/r15/ec2_rollouts.sh "azureuser@${IP}:lfm3/"
rsync -az -e "ssh -i $AK" --exclude apps --exclude assets --exclude docs android_world "azureuser@${IP}:lfm3/"
S '~/venv/bin/pip -q install android_env==1.2.3 dm-env==1.6 immutabledict==2.0.0 absl-py==2.1.0 numpy==1.26.3 pillow==13.0.0 requests==2.34.2 protobuf==5.29.5 grpcio==1.85.1 portpicker==1.6.0 dm-tree==0.1.10 > /dev/null 2>&1
export ANDROID_HOME=$HOME/android PATH=$HOME/android/platform-tools:$HOME/android/emulator:$HOME/android/cmdline-tools/latest/bin:$PATH ADB=$HOME/android/platform-tools/adb
echo no | avdmanager create avd -n ma-pool -k "system-images;android-33;google_apis;x86_64" -d pixel_6 >/dev/null 2>&1; C=~/.android/avd/ma-pool.avd/config.ini
sed -i -E -e "s/^hw\.ramSize[ ]*=.*/hw.ramSize=3072/" -e "s/^disk\.dataPartition\.size[ ]*=.*/disk.dataPartition.size=8G/" $C
cd ~/lfm3 && mkdir -p logs results/round15/pool && (setsid nohup emulator -avd ma-pool -port 5570 -grpc 8570 -no-window -no-audio -no-boot-anim -gpu swiftshader_indirect > logs/emulator_pool_5570.log 2>&1 < /dev/null &)
for i in $(seq 1 90); do [ "$(adb -s emulator-5570 shell getprop sys.boot_completed 2>/dev/null | tr -d "\r")" = 1 ] && break; sleep 5; done
timeout 1200 ~/venv/bin/python eval/pool/setup_pool_avd.py --serial emulator-5570 --apks data/pool_apks > logs/setup_pool.log 2>&1; grep -c pool_base logs/setup_pool.log' | sed "s/^/  snapshot lines: /"
# tunnel: this VM -> EC2 (restricted key: port forwarding to EC2 localhost:18080-18082 only)
aws ec2 authorize-security-group-ingress --region us-west-2 --group-id "${EC2_SG:?}" \
  --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=$IP/32,Description=azure-$N}]" > /dev/null 2>&1
scp -q -i $AK $HOME/.ssh/r15_az_to_ec2 "azureuser@${IP}:.ssh/r15_ec2"
S "chmod 600 ~/.ssh/r15_ec2; printf '#!/bin/bash\nwhile true; do ssh -N -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=accept-new -i ~/.ssh/r15_ec2 -L 18080:localhost:18080 -L 18081:localhost:18081 -L 18082:localhost:18082 ubuntu@${EC2} >> ~/tunnel.log 2>&1; sleep 5; done\n' > ~/tunnel.sh; chmod +x ~/tunnel.sh; (setsid nohup ~/tunnel.sh > /dev/null 2>&1 < /dev/null &); sleep 10; curl -s --max-time 5 127.0.0.1:18080/health" | sed "s/^/  model via tunnel: /"
S 'cd ~/lfm3 && export ANDROID_HOME=$HOME/android ADB=$HOME/android/platform-tools/adb PATH=$HOME/android/platform-tools:$HOME/android/emulator:$PATH; timeout 1200 ~/venv/bin/python eval/pool/validate.py --serial emulator-5570 --k 1 --only settings_dark_theme,clock_alarm_set,notes_append_line --out results/round15/pool/validation_azure.json 2>&1 | grep -E "^VALIDATION"' | sed "s/^/  /"
echo "$N $R $IP" >> /tmp/r15_azure_vms.txt
log "ready"
