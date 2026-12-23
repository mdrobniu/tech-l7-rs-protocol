#include <cstring>
// Test startu lacznosci: ramki sterownika z nagrania (od sondy) -> ModuleEmu; odpowiedzi porownane bajt w bajt z modulem. Uzycie: test_start <log tech_raw> [od HH:MM:SS do HH:MM:SS]
#include "tech_link.h"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <regex>
int main(int argc,char**argv){
  std::ifstream in(argv[1]); std::string l; std::regex re("^\\S+ (\\S+) \\[D\\]\\[f:\\d+\\]: (\\d) (\\S+) ([0-9A-F.]+) \\(");
  struct R{int line; double ms; std::vector<uint8_t> f;}; std::vector<R> rows;
  while(std::getline(in,l)){ std::smatch m; if(!std::regex_search(l,m,re)) continue; if(m[1].str()<(argc>2?argv[2]:"10:15:29")) continue; if(m[1].str()>(argc>3?argv[3]:"10:15:33")) break;
    std::string h=m[4]; std::vector<uint8_t> f; for(size_t i=0;i+1<h.size();i+=3) f.push_back(strtol(h.substr(i,2).c_str(),0,16)); rows.push_back({atoi(m[2].str().c_str()),atof(m[3].str().c_str()),f}); }
  size_t i=0; while(i<rows.size() && !(rows[i].line==2 && (techlink::Slave::is_probe(rows[i].f.data(),rows[i].f.size()) || techlink::Slave::is_discovery(rows[i].f.data(),rows[i].f.size())))) i++;
  if(i+1>=rows.size()){ printf("brak sondy\n"); return 2; }
  // opis modulu = tresc z nagrania (88 B) - bierzemy z ramki DANE modulu
  techlink::ModuleEmu emu; emu.send_id=false; emu.send_acks=false;
  for(auto&r:rows) if(r.line==3 && r.f.size()>100){ emu.hello_cfg.assign(r.f.begin()+22,r.f.begin()+22+88); break; }
  // zimny start sterownika: modul nie wysyla powitania, tylko odpowiada opisem - MAC i adresy bierzemy z tej odpowiedzi w nagraniu
  if(emu.hello_cfg.empty()) for(auto&r:rows) if(r.line==3 && r.f.size()>60){
    auto find=[&](uint8_t a,uint8_t b,size_t n,uint8_t*out){ for(size_t k=22;k+3+n<=r.f.size();k++) if(r.f[k]==a&&r.f[k+1]==b&&r.f[k+2]==0){ memcpy(out,&r.f[k+3],n); return true; } return false; };
    uint8_t mac[6]={0},ip[4]={0},mk[4]={0},gw[4]={0},dns[4]={0};
    if(find(0x0a,0x14,6,mac)&&find(0x06,0x02,4,ip)&&find(0x06,0x03,4,mk)&&find(0x06,0x04,4,gw)&&find(0x06,0x05,4,dns)){ emu.set_hello(mac,"0000",ip,mk,gw,dns); emu.send_acks=true; break; } }
  long ok=0,bad=0;
  for(;i+1<rows.size();i+=2){
    if(rows[i].line!=2||rows[i+1].line!=3) { printf("kolejnosc zaburzona przy %zu\n",i); break; }
    auto r=emu.on_frame(rows[i].f.data(),rows[i].f.size(),(uint32_t)rows[i].ms);
    std::vector<uint8_t> got(r.begin(), r.size()>=4? r.end()-4 : r.end());
    if(got==rows[i+1].f) ok++; else { bad++; if(bad<4){ printf("ROZNICA %zu\n oczekiwane:",i); for(auto b:rows[i+1].f) printf(" %02x",b); printf("\n automat   :"); for(auto b:got) printf(" %02x",b); printf("\n"); } }
  }
  printf("start: wymian %ld, zgodnych bajt w bajt %ld, roznych %ld\n",ok+bad,ok,bad); return bad?1:0; }
