# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.21)

project(venus LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)
set(CMAKE_VISIBILITY_INLINES_HIDDEN ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(gman CONFIG REQUIRED)

add_library(marblescar MODULE shaders/marblescar.cpp)
target_link_libraries(marblescar PRIVATE gman::gman)
set_target_properties(marblescar PROPERTIES PREFIX "lib" SUFFIX ".so")
