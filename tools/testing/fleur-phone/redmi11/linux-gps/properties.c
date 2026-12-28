extern void *dlsym(void*, const char*);
extern int strcmp(const char*,const char*);
extern char *strcpy(char*,const char*);
int property_get(const char *key,char *out,const char *def){
 if(!strcmp(key,"persist.vendor.connsys.chipid")){strcpy(out,"0x6781");return 6;}
 if(!strcmp(key,"vendor.connsys.adie.chipid")){strcpy(out,"0x6631");return 6;}
 if(!strcmp(key,"vendor.connsys.driver.ready")){strcpy(out,"yes");return 3;}
 int (*fn)(const char*,char*,const char*)=dlsym((void*)-1,"property_get");
 return fn(key,out,def);
}
