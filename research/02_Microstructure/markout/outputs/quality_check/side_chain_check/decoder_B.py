"""QMS94 blind decoder B. Independent implementation; no project imports.

Sources are cached and pinned in sources/manifest.json. eth_abi performs ABI
decoding; terminal groups are located from OrdersMatched and corroborated with
OrderFilled. There is no notification side/size input or matching decision.
Only files in the explicit blind packet/cache and this scratch directory are read.
"""
import argparse
from collections import Counter
from functools import lru_cache
import hashlib
import importlib.metadata
import json
from pathlib import Path
import re
import sys

from eth_abi import decode, encode
from eth_utils import keccak


EXCHANGE = '0xe111180000d2663c0091e4f400237545b87b996b'
CTF = '0x4d97dcd97ec945f40cf65f87097ace5ea0476045'
ZERO = '0x' + '00' * 32
INPUT_ROOT = Path('C:/polybot_recorder/task7_runs/side_chain_check_2026-10-08')
OUTPUT_ROOT = Path(__file__).resolve().parent
INPUT_PINS = {
    'blind_packet/cases.json': 'b3d79f62d412327e0f58b5298bca2eaa15051a6a31f762eec5ec862e52532565',
    'fetch_manifest.json': '0c883aaa940876a362a9b152e388d79db545537c70e789cac796eb0e7efcfc34',
    'exchange_code_provenance.json': '3c2a5624ab9b4e97cef9090380f1befda29fbdf2957c79d6083d802756671539',
}
SIGNATURES = {
    'OF': 'OrderFilled(bytes32,address,address,uint8,uint256,uint256,uint256,uint256,bytes32,bytes32)',
    'OM': 'OrdersMatched(bytes32,address,uint8,uint256,uint256,uint256)',
    'FEE': 'FeeCharged(address,uint256)',
    'V1_OF': 'OrderFilled(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)',
    'V1_OM': 'OrdersMatched(bytes32,address,uint256,uint256,uint256,uint256)',
    'SPLIT': 'PositionSplit(address,address,bytes32,bytes32,uint256[],uint256)',
    'MERGE': 'PositionsMerge(address,address,bytes32,bytes32,uint256[],uint256)',
    'TRANSFER': 'Transfer(address,address,uint256)',
    'SINGLE': 'TransferSingle(address,address,address,uint256,uint256)',
    'BATCH': 'TransferBatch(address,address,address,uint256[],uint256[])',
}
TOPICS = {name: '0x' + keccak(text=sig).hex() for name, sig in SIGNATURES.items()}
TOPIC_NAMES = {v: k for k, v in TOPICS.items()}
CORE = ('emitter', 'order_hash', 'owner', 'side', 'token', 'maker_amount', 'taker_amount')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hexbytes(value, length=None):
    require(isinstance(value, str) and re.fullmatch(r'0x(?:[0-9a-fA-F]{2})*', value), 'bad hex bytes')
    result = bytes.fromhex(value[2:])
    require(length is None or len(result) == length, 'bad hex width')
    return result


def quantity(value):
    require(isinstance(value, str) and re.fullmatch(r'0x(?:0|[1-9a-fA-F][0-9a-fA-F]*)', value), 'bad RPC quantity')
    return int(value, 16)


def addr_topic(value):
    return decode(['address'], hexbytes(value, 32), strict=True)[0]


def abi(types, data):
    payload = hexbytes(data)
    values = decode(types, payload, strict=True)
    # Reject trailing bytes, noncanonical offsets and malformed padding.
    require(encode(types, values) == payload, 'noncanonical ABI data')
    return values


def decode_order(log):
    topics = log['topics']
    name = TOPIC_NAMES.get(topics[0].lower())
    require(name in ('OF', 'OM'), 'not a V2 order event')
    require(len(topics) == (4 if name == 'OF' else 3), 'wrong order topic count')
    for topic in topics:
        hexbytes(topic, 32)
    types = ['uint8', 'uint256', 'uint256', 'uint256']
    if name == 'OF':
        types += ['uint256', 'bytes32', 'bytes32']
    values = abi(types, log['data'])
    require(values[0] in (0, 1), 'unknown side enum')
    result = {
        'kind': name, 'index': quantity(log['logIndex']),
        'emitter': '0x' + hexbytes(log['address'], 20).hex(),
        'order_hash': topics[1].lower(), 'owner': addr_topic(topics[2]),
        'side': ('BUY', 'SELL')[values[0]], 'token': values[1],
        'maker_amount': values[2], 'taker_amount': values[3],
        'shares': values[3] if values[0] == 0 else values[2],
    }
    if name == 'OF':
        result.update(taker=addr_topic(topics[3]), fee=values[4])
    return result


@lru_cache(maxsize=None)
def position_id(collateral, condition, index_set):
    """CTHelpers for parentCollectionId=0; Python modular sqrt, not assembly."""
    prime = 21888242871839275222246405745257275088696311157297823662689037894645226208583
    seed = int.from_bytes(keccak(hexbytes(condition, 32) + index_set.to_bytes(32, 'big')), 'big')
    odd = seed >> 255
    x = seed
    while True:
        x = (x + 1) % prime
        square = (x * x * x + 3) % prime
        y = pow(square, (prime + 1) // 4, prime)
        if y * y % prime == square:
            break
    if y % 2 != odd:
        y = prime - y
    collection = x ^ ((y % 2) << 254)
    return int.from_bytes(keccak(hexbytes(collateral, 20) + collection.to_bytes(32, 'big')), 'big')


def decode_ctf(log):
    topics = log['topics']
    require(len(topics) == 4, 'wrong CTF topic count')
    for topic in topics:
        hexbytes(topic, 32)
    collateral, partition, amount = abi(['address', 'uint256[]', 'uint256'], log['data'])
    parent, condition = topics[2].lower(), topics[3].lower()
    result = {
        'kind': TOPIC_NAMES[topics[0].lower()], 'index': quantity(log['logIndex']),
        'stakeholder': addr_topic(topics[1]), 'collateral': collateral,
        'parent': parent, 'condition': condition, 'partition': list(partition), 'amount': amount,
        'tokens': [],
    }
    if parent == ZERO and sorted(partition) == [1, 2]:
        result['tokens'] = sorted(position_id(collateral, condition, x) for x in (1, 2))
    return result


def route_for(group, makers, ctf_events):
    """Descriptive settlement route; failure here never drops a terminal pair."""
    errors = []
    direct, same = [], []
    if not makers:
        errors.append('no_constituent_OrderFilled')
    for m in makers:
        if m['taker'] != group['owner']:
            errors.append('constituent_counterparty_not_terminal_owner')
        if m['side'] != group['side'] and m['token'] == group['token']:
            direct.append(m)
        elif m['side'] == group['side'] and m['token'] != group['token']:
            same.append(m)
        else:
            errors.append('constituent_side_token_relation_invalid')
    if sum(m['shares'] for m in makers) != group['shares']:
        errors.append('constituent_share_sum_differs')
    expected_op = 'SPLIT' if group['side'] == 'BUY' else 'MERGE'
    evidence = []
    if same:
        pair = {group['token']} | {m['token'] for m in same}
        expected_amount = sum(m['shares'] for m in same)
        evidence = [e for e in ctf_events if e['kind'] == expected_op
                    and set(e['tokens']) == pair and len(pair) == 2
                    and e['amount'] == expected_amount]
        if len(evidence) != 1:
            errors.append('no_unique_CTF_operation_for_complement_pair_and_amount')
        if len(ctf_events) != 1:
            errors.append('extra_CTF_operations_in_group_interval')
    elif ctf_events:
        errors.append('CTF_operation_in_apparently_direct_group')
    if errors:
        route = 'UNKNOWN'
        components = []
    else:
        components = (['DIRECT'] if direct else []) + (['MINT' if group['side'] == 'BUY' else 'MERGE'] if same else [])
        route = 'DIRECT_ONLY' if not same else ('MINT_CONTAINING' if group['side'] == 'BUY' else 'MERGE_CONTAINING')
    return {
        'route': route, 'route_components': components, 'route_notes': sorted(set(errors)),
        'constituent_of_log_indices': [m['index'] for m in makers],
        'constituent_shares_sum': sum(m['shares'] for m in makers),
        'ctf_evidence': evidence,
    }


def analyze_logs(logs, requested_token):
    """Find every terminal group, then filter only on token. No WS amount input."""
    orders, ctf_events, problems = [], [], []
    inventory = Counter()
    foreign_v2, v1, unknown_exchange = [], [], []
    for log in logs:
        emitter = log['address'].lower()
        topic = log['topics'][0].lower() if log['topics'] else '(anonymous)'
        name = TOPIC_NAMES.get(topic, topic)
        idx = quantity(log['logIndex'])
        inventory[(emitter, name)] += 1
        if name in ('V1_OF', 'V1_OM'):
            v1.append({'index': idx, 'emitter': emitter, 'kind': name})
        if name in ('OF', 'OM') and emitter != EXCHANGE:
            foreign_v2.append({'index': idx, 'emitter': emitter, 'kind': name})
        if emitter == EXCHANGE and name not in ('OF', 'OM', 'FEE'):
            unknown_exchange.append({'index': idx, 'topic': topic})
        try:
            if emitter == EXCHANGE and name in ('OF', 'OM'):
                orders.append(decode_order(log))
            elif emitter == CTF and name in ('SPLIT', 'MERGE'):
                ctf_events.append(decode_ctf(log))
            elif emitter == EXCHANGE and name == 'FEE':
                require(len(log['topics']) == 2, 'wrong fee topic count')
                addr_topic(log['topics'][1])
                abi(['uint256'], log['data'])
        except Exception as exc:
            problems.append({'index': idx, 'kind': name, 'error': str(exc)})
    orders.sort(key=lambda x: x['index'])
    fills = [x for x in orders if x['kind'] == 'OF']
    matches = [x for x in orders if x['kind'] == 'OM']
    raw_om = [quantity(l['logIndex']) for l in logs
              if l['address'].lower() == EXCHANGE and l['topics'] and l['topics'][0].lower() == TOPICS['OM']]
    raw_of = [quantity(l['logIndex']) for l in logs
              if l['address'].lower() == EXCHANGE and l['topics'] and l['topics'][0].lower() == TOPICS['OF']]
    groups, paired_indices, used_constituents, unpaired_om, alternative_matches = [], set(), set(), [], []
    for om in matches:
        exact = [of for of in fills if of['taker'] == EXCHANGE
                 and all(of[k] == om[k] for k in CORE)]
        adjacent = [of for of in exact if of['index'] + 1 == om['index']]
        if len(adjacent) != 1:
            unpaired_om.append({'om_log_index': om['index'],
                                'field_matching_of_indices': [f['index'] for f in exact]})
            continue
        of = adjacent[0]
        paired_indices.add(of['index'])
        if len(exact) > 1:
            alternative_matches.append({'om_log_index': om['index'],
                                        'field_matching_of_indices': [f['index'] for f in exact]})
        previous = max((i for i in raw_om if i < om['index']), default=-1)
        makers = [f for f in fills if previous < f['index'] < of['index']]
        used_constituents.update(f['index'] for f in makers)
        local_ctf = [e for e in ctf_events if previous < e['index'] < of['index']]
        group = {k: om[k] for k in ('order_hash', 'owner', 'side', 'token', 'maker_amount', 'taker_amount', 'shares')}
        group.update(of_log_index=of['index'], om_log_index=om['index'])
        group.update(route_for(group, makers, local_ctf))
        if any(previous < p['index'] < om['index'] for p in problems):
            group['route'] = 'UNKNOWN'
            group['route_components'] = []
            group['route_notes'].append('malformed_event_in_group_interval')
        groups.append(group)
    repeated = Counter(f['order_hash'] for f in fills)
    audit = {
        'n_raw_OrderFilled': len(raw_of), 'n_raw_OrdersMatched': len(raw_om),
        'groups': groups, 'malformed': problems, 'unpaired_OrdersMatched': unpaired_om,
        'unaccounted_OrderFilled_indices': sorted(set(raw_of) - paired_indices - used_constituents),
        'alternative_exact_field_matches': alternative_matches,
        'repeated_OrderFilled_hashes': {k: v for k, v in repeated.items() if v > 1},
        'V1_events': v1, 'foreign_V2_events': foreign_v2,
        'unknown_exchange_topics': unknown_exchange,
        'event_inventory': [{'emitter': e, 'event': n, 'count': v}
                            for (e, n), v in sorted(inventory.items())],
        'ctf_operations': ctf_events,
    }
    return [g for g in groups if g['token'] == requested_token], audit


def check_receipt(receipt, header, tx, finalized_head):
    require(receipt['transactionHash'].lower() == tx, 'receipt transaction mismatch')
    height = quantity(receipt['blockNumber'])
    require(height == quantity(header['number']) <= finalized_head, 'block number/finalization mismatch')
    require(receipt['blockHash'].lower() == header['hash'].lower(), 'block hash mismatch')
    tx_index = quantity(receipt['transactionIndex'])
    require(header['transactions'][tx_index].lower() == tx, 'transaction missing at claimed header position')
    require(quantity(receipt['status']) in (0, 1), 'unknown receipt status')
    indices = []
    for log in receipt['logs']:
        require(log['removed'] is False, 'removed log')
        for field in ('transactionHash', 'transactionIndex', 'blockNumber', 'blockHash'):
            require(log[field].lower() == receipt[field].lower(), 'log membership mismatch: ' + field)
        if 'blockTimestamp' in log:
            require(quantity(log['blockTimestamp']) == quantity(header['timestamp']), 'log/header timestamp mismatch')
        hexbytes(log['address'], 20)
        for t in log['topics']:
            hexbytes(t, 32)
        hexbytes(log['data'])
        indices.append(quantity(log['logIndex']))
    require(indices == sorted(set(indices)), 'duplicate or unordered log indices')
    require(not indices or indices == list(range(indices[0], indices[-1] + 1)), 'gap in receipt log indices')
    require(quantity(receipt['status']) != 0 or not receipt['logs'], 'failed receipt contains logs')


def decimalize(value):
    if type(value) is int:
        return str(value)
    if isinstance(value, dict):
        return {k: decimalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [decimalize(v) for v in value]
    return value


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n', encoding='utf-8', newline='\n')


def run(output_name):
    require(re.fullmatch(r'[A-Za-z0-9_-]+\.json', output_name), 'output must be a JSON basename')
    output = OUTPUT_ROOT / output_name
    diagnostic = OUTPUT_ROOT / (output.stem + '_diagnostics.json')
    require(not output.exists() and not diagnostic.exists(), 'refusing to overwrite decoder output')
    readset = {}
    source_manifest = json.loads((OUTPUT_ROOT / 'sources/manifest.json').read_text())
    for name, info in source_manifest.items():
        require(re.fullmatch(r'[A-Za-z0-9_]+\.sol', name), 'bad source filename')
        require(hashlib.sha256((OUTPUT_ROOT / 'sources' / name).read_bytes()).hexdigest() == info['sha256'],
                'cached source hash mismatch: ' + name)

    def pinned_json(relative, expected=None):
        path = INPUT_ROOT / relative
        raw = path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        require(expected is None or sha == expected, 'input hash mismatch: ' + relative)
        readset[relative] = sha
        return json.loads(raw)

    manifest = pinned_json('fetch_manifest.json', INPUT_PINS['fetch_manifest.json'])
    cases = pinned_json('blind_packet/cases.json', INPUT_PINS['blind_packet/cases.json'])
    provenance = pinned_json('exchange_code_provenance.json', INPUT_PINS['exchange_code_provenance.json'])
    require(set(manifest['chain_id_by_provider'].values()) == {137}, 'wrong reported chain')
    require(manifest['all_sampled_blocks_finalized'] is True, 'not reported finalized')
    require(not manifest['failures'] and not manifest['problems'], 'fetch manifest problems')
    ids = [c['case_id'] for c in cases]
    require(ids == sorted(set(ids)), 'case IDs not unique/sorted')
    txs = set()
    for c in cases:
        require(set(c) == {'case_id', 'tx', 'token'}, 'unexpected case fields: blindness boundary')
        require(re.fullmatch(r'[0-9a-f]{20}', c['case_id']), 'bad case ID')
        require(re.fullmatch(r'0x[0-9a-f]{64}', c['tx']), 'bad case tx')
        require(re.fullmatch(r'[1-9][0-9]*', c['token']) and int(c['token']) < 2**256, 'bad token')
        txs.add(c['tx'])
    require(len(txs) == len(cases) == 2050, 'case multiplicity/count mismatch')
    require(txs == set(manifest['receipts']), 'receipt manifest coverage mismatch')
    headers = {}
    for block, pin in manifest['blocks'].items():
        require(re.fullmatch(r'[1-9][0-9]*', block), 'invalid block path')
        envelope = pinned_json('blocks/' + block + '.json', pin)
        h = envelope['response']['result']
        require(quantity(h['number']) == int(block), 'block filename/number mismatch')
        headers[int(block)] = h
    results, audits, used_blocks = {}, {}, set()
    for case in cases:
        tx = case['tx']
        envelope = pinned_json('receipts/' + tx + '.json', manifest['receipts'][tx])
        receipt = envelope['response']['result']
        require(isinstance(receipt, dict), 'missing receipt')
        height = quantity(receipt['blockNumber'])
        check_receipt(receipt, headers[height], tx, manifest['finalized_head'])
        used_blocks.add(height)
        candidates, audit = analyze_logs(receipt['logs'], int(case['token']))
        results[case['case_id']] = {
            'case_id': case['case_id'], 'tx': tx, 'receipt_status': quantity(receipt['status']),
            'block_number': height, 'n_groups_total': len(audit['groups']), 'candidates': candidates,
        }
        audits[case['case_id']] = audit
    require(used_blocks == set(headers), 'unused/missing block headers')
    require([min(used_blocks), max(used_blocks)] == manifest['sampled_block_range'], 'block range mismatch')
    counts = {
        'cases': len(cases), 'receipts_verified': len(txs), 'headers_verified': len(headers),
        'receipt_status': dict(Counter(str(x['receipt_status']) for x in results.values())),
        'groups_per_case': dict(Counter(str(x['n_groups_total']) for x in results.values())),
        'candidates_per_case': dict(Counter(str(len(x['candidates'])) for x in results.values())),
        'routes': dict(Counter(g['route'] for a in audits.values() for g in a['groups'])),
        'route_components': dict(Counter('+'.join(g['route_components']) for a in audits.values() for g in a['groups'])),
        'route_note_counts': dict(Counter(n for a in audits.values() for g in a['groups'] for n in g['route_notes'])),
    }
    for key in ['malformed', 'unpaired_OrdersMatched', 'unaccounted_OrderFilled_indices',
                'alternative_exact_field_matches', 'repeated_OrderFilled_hashes',
                'V1_events', 'foreign_V2_events', 'unknown_exchange_topics']:
        counts[key + '_cases'] = sum(bool(a[key]) for a in audits.values())
    inventory = Counter()
    for audit in audits.values():
        for row in audit['event_inventory']:
            inventory[(row['emitter'], row['event'])] += row['count']
    diagnostics = {
        'counts': counts, 'cases': audits, 'verified_input_readset': readset,
        'source_manifest': source_manifest,
        'event_signatures': SIGNATURES, 'event_topics': TOPICS,
        'event_inventory': [{'emitter': e, 'event': n, 'count': v} for (e, n), v in sorted(inventory.items())],
        'environment': {'python': sys.version, 'eth_abi': importlib.metadata.version('eth_abi'),
                        'eth_utils': importlib.metadata.version('eth_utils')},
        'input_code_provenance_record_only': provenance,
        'limitations': [
            'No WS side, size, price or sample membership read. No notification matching or verdict performed.',
            'Cache hashes and internal receipt/header consistency checked; no independent RPC or receipt-trie proof.',
            'Runtime bytecode provenance is the pinned supplied record, not independently fetched bytecode.',
            'Route constituents use intervals between same-emitter OrdersMatched events; anomalies remain explicit.',
            'All integers in decoded output are decimal strings; diagnostic counts are JSON integers.',
        ],
    }
    write_json(output, decimalize(results))
    write_json(diagnostic, diagnostics)
    print(json.dumps(counts, indent=2, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='decoded_B.json', help='New JSON basename in this scratch directory')
    run(parser.parse_args().output)
