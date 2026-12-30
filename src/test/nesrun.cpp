// Headless warpnes runner for the SMB hack tests.
// nesrun ROM SCRIPT   -- script lines:
//   run N [BUTTONS]        run N frames holding buttons (letters ABsSUDLR, '-' none)
//   shot FILE.ppm          save the current picture
//   peek ADDR LEN          print bytes (RAM $0000-$07FF, WRAM $6000-$7FFF)
//   poke ADDR VAL          write a byte (RAM / WRAM only)
//   save FILE / load FILE  save state
//   until ADDR VAL MAXFRAMES [BUTTONS]  run until byte==VAL
//   echo TEXT
#include "warpnes/source/Emulation/WarpNES.hpp"
#include "warpnes/source/Emulation/ControllerSDL.hpp"
#include "warpnes/source/Configuration.hpp"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
static void setButtons(WarpNES& n, const std::string& b) {
    const char* map = "ABsSUDLR";
    for (int i = 0; i < 8; i++)
        n.getController1().setButtonState(PLAYER_1, (ControllerButton)i, b.find(map[i]) != std::string::npos);
}
static uint8_t peek(WarpNES& n, int a) {
    if (a < 0x2000 || (a >= 0x6000 && a < 0x8000) || a >= 0x8000) return n.readMemory(a);
    return 0;
}
int main(int argc, char** argv) {
    if (argc < 3) { fprintf(stderr, "nesrun ROM SCRIPT\n"); return 2; }
    WarpNES nes;
    if (!nes.loadROM(argv[1])) { fprintf(stderr, "load failed\n"); return 1; }
    nes.reset();
    std::ifstream sc(argv[2]);
    std::string line; long frame = 0;
    static uint16_t buf[256 * 240];
    while (std::getline(sc, line)) {
        std::istringstream is(line); std::string cmd; is >> cmd;
        if (cmd.empty() || cmd[0] == '#') continue;
        if (cmd == "run") { int nf; std::string b = "-"; is >> nf >> b; setButtons(nes, b); for (int i = 0; i < nf; i++, frame++) nes.update(); }
        else if (cmd == "until") { std::string a; int v, mx; std::string b = "-"; is >> a >> v >> mx >> b; int ad = strtol(a.c_str(), 0, 16); setButtons(nes, b);
            int i = 0; for (; i < mx && peek(nes, ad) != v; i++, frame++) nes.update(); printf("until %s==%d after %d frames (frame %ld)\n", a.c_str(), v, i, frame); }
        else if (cmd == "shot") { std::string f; is >> f; nes.render16(buf); FILE* o = fopen(f.c_str(), "wb"); fprintf(o, "P6 256 240 255\n");
            for (int i = 0; i < 256 * 240; i++) { uint16_t p = buf[i]; fputc(((p >> 11) & 31) * 255 / 31, o); fputc(((p >> 5) & 63) * 255 / 63, o); fputc((p & 31) * 255 / 31, o); } fclose(o); }
        else if (cmd == "peek") { std::string a; int len; is >> a >> len; int ad = strtol(a.c_str(), 0, 16); printf("%04X:", ad); for (int i = 0; i < len; i++) printf(" %02X", peek(nes, ad + i)); printf("\n"); }
        else if (cmd == "poke") { std::string a, v; is >> a >> v; nes.writeMemory(strtol(a.c_str(), 0, 16), strtol(v.c_str(), 0, 16)); }
        else if (cmd == "save") { std::string f; is >> f; nes.saveState(f); }
        else if (cmd == "load") { std::string f; is >> f; nes.loadState(f); }
        else if (cmd == "dump") { std::string f; is >> f; FILE* o = fopen(f.c_str(), "wb");
            fwrite(nes.getPPU()->getVRAM(), 1, 2048, o);                       // name tables
            for (int a = 0; a < 0x800; a++) fputc(peek(nes, a), o);            // RAM
            for (int a = 0x6000; a < 0x8000; a++) fputc(peek(nes, a), o);      // work RAM
            fclose(o); }
        else if (cmd == "echo") { std::string rest; std::getline(is, rest); printf("%s\n", rest.c_str()); }
        fflush(stdout);
    }
    return 0;
}
