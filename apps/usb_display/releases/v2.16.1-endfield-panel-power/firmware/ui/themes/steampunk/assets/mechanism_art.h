#ifndef MECHANISM_ART_H
#define MECHANISM_ART_H
#include <stdint.h>
#define STEAM_MECH_FRAMES 60
#define STEAM_TEAR_W 64
#define STEAM_TEAR_H 80
#define STEAM_CRANK_W 68
#define STEAM_CRANK_H 28
extern const uint16_t steam_tear_rim[5120],steam_tear_gears[307200],steam_crank_frames[114240];
extern const uint8_t steam_tear_alpha[5120],steam_tear_inside[5120],steam_crank_alpha[1904];
#endif
