#!/bin/bash
# Pull the app-coverage rollouts from every host into uniquely named local folders (judge keys = id + folder name).
cd /Users/alpha/lfm3-android; . logs/r15_cloud.env; R=results/round15/rollouts
rsync -a -e "ssh -i $HOME/.ssh/ma_pool_aws.pem" ubuntu@$EC2_IP:/home/ubuntu/lfm3/$R/fdroid_main/ $R/fd_ec2_main/ 2>/dev/null
for spec in "52.237.178.62 az5 fdroid_main main" "4.154.163.111 az1 fdroid_teacher teacher" "52.238.26.186 az4 fdroid_teacher teacher" "20.25.28.197 az3 fdroid_teacher teacher" "20.172.4.118 az2 fdroid_teacher teacher"; do
  set -- $spec
  mkdir -p $R/fd_$2_$4
  rsync -a -e "ssh -i $HOME/.ssh/ma_pool_azure" azureuser@$1:/home/azureuser/lfm3/$R/$3/ $R/fd_$2_$4/ < /dev/null 2>/dev/null
done
for d in fd_ec2_main fd_az5_main fd_az1_teacher fd_az4_teacher fd_az3_teacher fd_az2_teacher fdroid_main_mac fdroid_teacher_agy; do printf "%s %s\n" $d $(ls $R/$d/*.json 2>/dev/null | wc -l); done
