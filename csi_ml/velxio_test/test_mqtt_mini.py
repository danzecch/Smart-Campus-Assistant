"""
Compiles the MQTT_MINI and CSI_FEATURE blocks of xiao_csi_mqtt.ino natively (POSIX sockets instead of WiFiClient)
and runs them as a stand-in board against a real broker: receive CSI windows, run the model, publish results.

Usage: python test_mqtt_mini.py <topic> [seconds] [host]
"""
import os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "xiao_csi_mqtt", "xiao_csi_mqtt.ino")).read()
feature = re.search(r"// ==== CSI_FEATURE_BEGIN ====(.*)// ==== CSI_FEATURE_END ====", src, re.S).group(1)
mini = re.search(r"// ==== MQTT_MINI_BEGIN ====(.*)// ==== MQTT_MINI_END ====", src, re.S).group(1)
types = re.search(r"// ==== MQTT_TYPES_BEGIN ====(.*)// ==== MQTT_TYPES_END ====", src, re.S).group(1)
topic = sys.argv[1]
secs = int(sys.argv[2]) if len(sys.argv) > 2 else 15
host = sys.argv[3] if len(sys.argv) > 3 else "broker.hivemq.com"

main = r"""
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <sys/socket.h>
#include <time.h>
static int fd = -1;
static uint32_t ms(void){ struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return (uint32_t)(t.tv_sec*1000 + t.tv_nsec/1000000); }
static int tx(void* c, const uint8_t* b, int n){ int s=0; while(s<n){ int r=send(fd,b+s,n-s,0); if(r<=0){ if(errno==EAGAIN){usleep(1000);continue;} return -1;} s+=r;} return n; }
static int rx(void* c, uint8_t* b, int n){ int r=recv(fd,b,n,MSG_DONTWAIT); if(r>0) return r; if(r==0) return -1; return (errno==EAGAIN||errno==EWOULDBLOCK)?0:-1; }
static uint8_t buf[4200], inbuf[3924]; static int have=0, count=0;
static void onpub(mqtt_mini_t* m, const char* t, int tl, const uint8_t* p, int pl){ if(pl==3924){ memcpy(inbuf,p,pl); have=1; } }
int main(int argc, char** argv){
  const char* host=argv[1]; const char* topic=argv[2]; int secs=atoi(argv[3]);
  struct addrinfo h={0},*res; h.ai_socktype=SOCK_STREAM;
  if(getaddrinfo(host,"1883",&h,&res)){ printf("dns failed\n"); return 1; }
  fd=socket(res->ai_family,res->ai_socktype,0);
  if(connect(fd,res->ai_addr,res->ai_addrlen)){ printf("tcp failed\n"); return 1; }
  mqtt_mini_t m={0}; m.tx=tx; m.rx=rx; m.now_ms=ms; m.on_publish=onpub; m.buf=buf; m.bufsize=sizeof(buf);
  if(mqtt_connect(&m,"mini-test",30,8000)){ printf("CONNACK failed\n"); return 1; }
  printf("connected\n");
  char tc[128], tr[128], th[128]; snprintf(tc,128,"%s/csi",topic); snprintf(tr,128,"%s/result",topic); snprintf(th,128,"%s/hello",topic);
  mqtt_subscribe(&m,tc); mqtt_publish(&m,th,(const uint8_t*)"mini board online",17);
  float hist[15]; int hn=0, hi=0; uint32_t t0=ms();
  while(ms()-t0 < (uint32_t)secs*1000){
    if(mqtt_poll(&m)<0){ printf("connection lost\n"); return 1; }
    if(!have){ usleep(5000); continue; } have=0;
    uint32_t seq; memcpy(&seq,inbuf,4);
    static csi_window_t w; csi_window_reset(&w); int16_t pk[49];
    for(int p=0;p<40;p++){ memcpy(pk,inbuf+4+p*98,98); csi_window_add_grouped(&w,pk); }
    float f=csi_feature(&w), pr=csi_prob(f);
    hist[hi]=pr; hi=(hi+1)%15; if(hn<15) hn++; float p30=0; for(int i=0;i<hn;i++) p30+=hist[i]; p30/=hn;
    int occ = hn>=5 ? (p30>0.5f) : -1;
    char body[256]; int bl=snprintf(body,256,"{\"room\":\"Z.1.09\",\"seq\":%u,\"feature\":%.5f,\"p\":%.4f,\"p30\":%.4f,\"occupied\":%d,\"cpu_us\":0,\"heap\":0}",seq,f,pr,p30,occ);
    if(mqtt_publish(&m,tr,(const uint8_t*)body,bl)){ printf("publish failed\n"); return 1; }
    count++;
  }
  printf("mini board: %d windows processed in %d s\n", count, secs); return 0;
}
"""
tmp = tempfile.mkdtemp()
c, exe = os.path.join(tmp, "m.c"), os.path.join(tmp, "m")
open(c, "w").write("#include <stdint.h>\n#include <string.h>\n#include <math.h>\n" + types + feature + mini + main)
subprocess.run(["cc", "-O2", "-Wall", "-Wno-unused-function", "-o", exe, c, "-lm"], check=True)
print(subprocess.run([exe, host, topic, str(secs)], capture_output=True, text=True).stdout)
