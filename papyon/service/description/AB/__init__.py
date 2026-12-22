# -*- coding: utf-8 -*-
#
# Copyright (C) 2007 Johann Prieur <johann.prieur@gmail.com>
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

name = "AB"
description = "Hotmail address book service"

from papyon import escargot
url = escargot.url("/abservice/abservice.asmx")

from .constants import *

from . import ABAdd

from . import ABFindAll

from . import ABContactAdd
from . import ABContactDelete
from . import ABContactUpdate

from . import ABGroupAdd
from . import ABGroupDelete
from . import ABGroupUpdate
from . import ABGroupContactAdd
from . import ABGroupContactDelete
