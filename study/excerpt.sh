#!/bin/sh
# Retain the main-thread totals, representative call paths and hottest PCs.
awk '/^Call graph:/{active=1} active && ++n<=32 {print}
     /Sort by top of stack/ {active=0; top=1}
     top && ++t<=15 {print}' "$1"
