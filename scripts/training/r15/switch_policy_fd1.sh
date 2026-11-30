#!/bin/bash
# Online expert iteration: Main's app-coverage runners (EC2 x4, ma-pool-az5 x2) switch from Main (:18080) to the
# iteration-1 model (:18083), sampling every app-coverage task once at T=0.7 into fdroid_fd1 (next round's on-policy data).
cd /Users/alpha/lfm3-android; . logs/r15_cloud.env
K=$HOME/.ssh/ma_pool_aws.pem; AK=$HOME/.ssh/ma_pool_azure
cat > /tmp/r15_switch_remote.sh <<'EOS'
#!/bin/bash
cd ~/lfm3
for p in $(pgrep -f "eval/pool/run_pool.py --serial"); do kill $p; done
sleep 6
sed -e 's#--out $R/fdroid_main --profiles#--out $R/fdroid_fd1 --profiles#; s#--label fdroid_main#--label fdroid_fd1#; s#> $R/fdroid_main.$sh.log#> $R/fdroid_fd1.$sh.log#; s#done_ids_$MODE.txt#done_ids_fd1.txt#' scripts/training/r15/fdroid_host.sh > scripts/training/r15/fdroid_host_fd1.sh
bash scripts/training/r15/fdroid_host_fd1.sh main 18083 "$@" 2>&1 | grep attempts
EOS
scp -q -i $K /tmp/r15_switch_remote.sh ubuntu@$EC2_IP:/home/ubuntu/ && ssh -i $K ubuntu@$EC2_IP 'bash ~/r15_switch_remote.sh 0 6 5570 5572 5574 5576'
scp -q -i $AK /tmp/r15_switch_remote.sh azureuser@52.237.178.62:/home/azureuser/ < /dev/null && ssh -i $AK azureuser@52.237.178.62 'bash ~/r15_switch_remote.sh 4 6 5570 5572' < /dev/null
