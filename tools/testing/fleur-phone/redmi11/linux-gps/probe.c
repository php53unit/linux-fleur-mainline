extern int printf(const char*,...), dprintf(int,const char*,...),sleep(int);
extern void *dlsym(void*,const char*),*dlopen(const char*,int);
extern char *dlerror(void);
extern int pthread_create(long*,void*,void*,void*);
int bind(int fd,unsigned char *p,int n){
 int (*fn)(int,void*,int)=dlsym((void*)-1,"bind");
 int r=fn(fd,p,n);
 dprintf(2,"bind %d %d %d %s = %d\n",fd,*p,n,p+2+!p[2],r);
 return r;
}
static void *worker(void *p){
 sleep(1);
 void *lib=dlopen("/vendor/lib64/hw/gps.default.so",2);
 if(!lib){dprintf(2,"dlerror %s\n",dlerror());return 0;}
 int (*init)()=dlsym(lib,"hal2mnl_gps_init");
 dprintf(2,"init %d\n",init());
 int (*start)()=dlsym(lib,"hal2mnl_gps_start");dprintf(2,"start %d\n",start());
 return 0;
}
__attribute__((constructor)) static void setup(void){long tid;pthread_create(&tid,0,worker,0);}
int __android_log_print(int pri,const char *tag,const char *fmt,...){
 __builtin_va_list va; __builtin_va_start(va,fmt);
 extern int vdprintf(int,const char*,__builtin_va_list);
 int r=vdprintf(2,fmt,va); __builtin_va_end(va);dprintf(2,"\n");return r;
}
extern int strcmp(const char*,const char*);
extern char *strcpy(char*,const char*);
int property_get(const char *key,char *out,const char *def){
 if(!strcmp(key,"persist.vendor.connsys.chipid")){strcpy(out,"0x6781");return 6;}
 if(!strcmp(key,"vendor.connsys.adie.chipid")){strcpy(out,"0x6631");return 6;}
 if(!strcmp(key,"vendor.connsys.driver.ready")){strcpy(out,"yes");return 3;}
 dprintf(2,"prop %s\n",key);
 int (*fn)(const char*,char*,const char*)=dlsym((void*)-1,"property_get");
 return fn(key,out,def);
}
