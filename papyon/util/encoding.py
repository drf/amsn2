# -*- coding: utf-8 -*-
#
# Copyright (C) 2009 Collabora Ltd.
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
#

from papyon.util.py3 import wbase64 as base64
import email.quoprimime
import email.base64mime
import re


PADDING = ('', '=', '==', 'A', 'A=', 'A==')

def fix_b64_padding(string):
    for pad in PADDING:
        try:
            base64.b64decode(string + pad)
            return string + pad
        except:
            continue
    return string

def b64_decode(string):
    for pad in PADDING:
        try:
            return base64.b64decode(string + pad)
        except:
            continue
    raise TypeError


# Match encoded-word strings in the form =?charset?q?Hello_World?=
ecre = re.compile(r'''
  =\?                   # literal =?
  (?P<charset>[^?]*?)   # non-greedy up to the next ? is the charset
  \?                    # literal ?
  (?P<encoding>[qb])    # either a "q" or a "b", case insensitive
  \?                    # literal ?
  (?P<encoded>.*?)      # non-greedy up to the next ?= is the encoded string
  \?=                   # literal ?=
  (?=[ \t]|$)           # whitespace or the end of the string
  ''', re.VERBOSE | re.IGNORECASE | re.MULTILINE)

def decode_rfc2047_string(string):
    if string is None:
        return None
    from email.header import decode_header
    from papyon.util.py3 import w2u
    if isinstance(string, bytes):
        string = string.decode('latin-1')
    result = []
    try:
        parts = decode_header(string)
    except Exception:
        return string
    for part, charset in parts:
        if isinstance(part, bytes):
            try:
                result.append(part.decode(charset or 'utf-8', 'replace'))
            except LookupError:
                result.append(part.decode('utf-8', 'replace'))
        else:
            result.append(part)
    return "".join(result)
