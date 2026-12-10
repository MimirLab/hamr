"""Accepted claims, cached portraits and voice inputs remain one dependency chain."""
from collections import Counter
from copy import deepcopy
from types import SimpleNamespace

import pytest

from audiobook import cast_actor,cast_analysis,cast_claims,cast_persona,cast_scene
from audiobook.core import digest,key


def test_saved_evidence_window_reconstructs_completed_packets_without_retagging_the_model():
    from audiobook import cast_evidence,dialogue_identity,planner
    from audiobook.core import Block,Document
    from audiobook.full_cast import Analysis

    doc=Document('The quay','text','packet-window-control',[
        Block('b'+str(i),f'Mira smiled at the guest. “Welcome to the quay, visitor {i},” said Mira.',{})
        for i in range(14)])
    graph=Analysis(doc,{'roles':{'mira':{'label':'Mira'}}},
                   identity_revision=dialogue_identity.for_rules(planner.RULES),
                   source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    profile={'profile':'verified-text-model','context':65536}
    receipt={'profile':profile,'role_evidence_revision':cast_evidence.ROLE_EVIDENCE_REVISION,
             'dossier':{'packet_context':4096,'packets':{}}}
    bounded=list(cast_evidence.packets(graph,4096,role_evidence_revision=receipt['role_evidence_revision']))
    ordinary=list(cast_evidence.packets(graph,65536,role_evidence_revision=receipt['role_evidence_revision']))
    assert key(bounded)!=key(ordinary)
    receipt['dossier']['packets']={p['id']:{'completed':True} for p in bounded}
    assert list(cast_analysis.dossier_packets(graph,receipt))==bounded
    assert not cast_analysis.missing_dossier_roles(bounded,receipt)
    legacy=deepcopy(receipt)
    del legacy['dossier']['packet_context']
    restored=list(cast_analysis.dossier_packets(graph,legacy))
    assert restored==ordinary and cast_analysis.missing_dossier_roles(restored,legacy)
    assert receipt['profile']==profile


@pytest.mark.parametrize('value',[True,0,1024,65537,'4096'])
def test_invalid_saved_evidence_window_is_not_silently_reinterpreted(value):
    from audiobook.core import Error

    with pytest.raises(Error,match='packet window'):
        cast_analysis.dossier_packet_context({'profile':{'context':65536},'dossier':{'packet_context':value}})


@pytest.fixture
def portrayal(monkeypatch):
    roles={role:{'id':role,'label':role.title()} for role in ('mira','jon')}
    analysis=SimpleNamespace(config={},roles=roles,source_voice_fit=27,source_presentations={},source_registers={},
        source_voice_introductions={},source_pronunciation={},reviewed_source_pronunciation={},
        series_portrayal={},series_embodiment={},block_order={},blocks={},
        discovery={'identity_revision':431,'block_scenes':{},'identity_links':[],
                   'dialogue_turns':[],'quotation_fragments':[]})
    calls=Counter()

    def acquire():
        calls['acquire']+=1
        return object()

    def archetype(runtime,name,claims,evidence,**kwargs):
        calls['archetype:'+name]+=1
        return [{'topic':'archetype','text':name+' meets others with a playful manner.',
                 'claims':list(claims)}],{}

    def supporting(runtime,labels,role,claims,evidence,**kwargs):
        calls['supporting:'+labels[role]]+=1
        return [{'topic':'public_mask','text':labels[role]+' presents a playful manner.',
                 'claims':list(claims)}],{}

    def voice(runtime,projection,**kwargs):
        calls['voice:'+projection['character']]+=1
        profile={field:values[0] for field,values in cast_actor.OPTIONS.items()}
        return {**profile,'texture':'clean and direct','gesture':'connected sweep',
                **kwargs['accent'],'habits':[]},{}

    monkeypatch.setattr(cast_persona,'write_archetype',archetype)
    monkeypatch.setattr(cast_persona,'write',supporting)
    monkeypatch.setattr(cast_persona,'verify',lambda acquire,sections,*args,**kwargs:(['supported']*len(sections),{}))
    monkeypatch.setattr(cast_actor,'request',voice)
    monkeypatch.setattr(cast_actor,'portrayal_gesture',lambda *args,**kwargs:('connected sweep',{}))
    packets=[]
    saved={}
    identifiers={}
    for role in roles:
        text=role.title()+' presents a playful manner. “You are not afraid of me.”'
        quoted=text.index('“')
        row={'id':role+'-source','source':{'block':role,'start':0,'end':len(text),
             'sha256':digest(text.encode()),'text':text},'chapter':'The quay','scene':1,
             'mentions':[{'role':role,'start':0,'end':len(role)}],
             'speech':[{'start':quoted,'end':len(text),'speaker':role,'basis':'explicit_reporting_clause'}]}
        good={'role':role,'facet':'public_mask','basis':'narrator_assertion','stance':'asserted',
              'scope':'identity','statement':role.title()+' presents a playful manner.',
              'support':[row['id']],'related_role':None}
        good['id']=key(good)[:24]
        bad={**good,'facet':'relationships','scope':'event',
             'statement':role.title()+' is not afraid of the other visitor.'}
        bad['id']=key({k:v for k,v in bad.items() if k!='id'})[:24]
        claims=[good,bad] if role=='mira' else [good]
        identifiers[role]=(good['id'],bad['id'])
        packet={'id':role+'-packet','role':role,'labels':{r:v['label'] for r,v in roles.items()},
                'evidence':[row],'check_claim_participant':False}
        packets.append(packet)
        witnesses={good['id']:[{'evidence':row['id'],'start':0,'end':quoted-1}],
                   bad['id']:[{'evidence':row['id'],'start':quoted,'end':len(text)}]}
        saved[packet['id']]={'completed':True,'windows':{'all':{
            'evidence':[row['id']],'claims':claims,'verdicts':{c['id']:'supported' for c in claims},
            'validity':{c['id']:c['scope'] for c in claims},
            'witnesses':{c['id']:witnesses[c['id']] for c in claims}}}}
    receipt={'role_evidence_revision':48,
             'dossier':{'revision':cast_claims.REVISION,'persona_revision':cast_persona.REVISION,
                        'packets':saved,'personas':{},'complete':False},
             'actors':{'revision':cast_actor.REVISION,'profiles':{},'complete':False},
             'scenes':{'revision':cast_scene.REVISION,'roles':{},'complete':False}}
    return analysis,packets,receipt,acquire,calls,identifiers


def finish(fixture,save=lambda *args:None):
    analysis,packets,receipt,acquire,_,_=fixture
    cast_analysis.complete_dossiers(acquire,analysis,packets,receipt,save)
    evidence=cast_analysis.accepted_dossier_evidence(analysis,packets,receipt['dossier'])
    return dict(cast_persona.biographies(evidence,receipt['dossier']))


def test_completed_portraits_reconcile_a_removed_claim_before_voice_design(portrayal):
    before=finish(portrayal)
    analysis,packets,receipt,_,calls,ids=portrayal
    original=deepcopy(receipt)
    count=Counter(calls)
    packets[0]['check_claim_participant']=True
    after=finish(portrayal)
    good,bad=ids['mira']
    assert bad in {c['id'] for c in before['mira']['claims']}
    assert {c['id'] for c in after['mira']['claims']}=={good}
    assert after['mira']['sections'] and all(bad not in s['claims'] for s in after['mira']['sections'])
    assert calls['voice:Mira']==count['voice:Mira']+1
    assert calls['voice:Jon']==count['voice:Jon']
    assert after['jon']==before['jon']
    assert receipt['actors']['profiles']['jon']==original['actors']['profiles']['jon']
    assert receipt['dossier']['packets']==original['dossier']['packets']


def test_unchanged_complete_stages_reuse_every_model_request(portrayal):
    before=finish(portrayal)
    saved=deepcopy(portrayal[2])
    calls=Counter(portrayal[4])
    assert finish(portrayal)==before
    assert portrayal[2]==saved
    assert portrayal[4]==calls


def test_bounded_native_stage_checkpoints_its_packet_window_and_reuses_requests(portrayal):
    analysis,packets,receipt,acquire,calls,_=portrayal
    receipt['profile']={'profile':'verified-model','context':65536}
    profile=deepcopy(receipt['profile'])
    snapshots=[]
    save=lambda *args:snapshots.append(deepcopy(receipt))
    cast_analysis.complete_dossiers(acquire,analysis,packets,receipt,save,
                                    profile=profile,packet_context=4096)
    assert snapshots and all(r['dossier']['packet_context']==4096 for r in snapshots)
    assert receipt['profile']==profile and cast_analysis.dossier_packet_context(receipt)==4096
    previous=deepcopy(receipt)
    count=Counter(calls)
    cast_analysis.complete_dossiers(acquire,analysis,packets,receipt,save,
                                    profile=profile,packet_context=4096)
    assert receipt==previous and calls==count


def test_native_actor_repair_keeps_the_raw_design_when_only_contrast_changed(portrayal,monkeypatch,tmp_path):
    from audiobook import cast_dossier_repair,cast_setup,local_text
    from audiobook.core import Document

    finish(portrayal)
    graph,packets,receipt,_,calls,_=portrayal
    graph.discovery['dialogue_turns']=[{'speaker':role,'scene':1,'parts':[{'block':role}]}
                                      for role in ('mira','jon')]
    graph.block_order={'mira':0,'jon':1}
    profile={'profile':'verified-model','context':4096}
    receipt['profile']=profile
    receipt['actors'].pop('contrast_revision',None)
    raw=deepcopy(receipt['actors']['profiles'])
    receipt['actors'].update(contrasts={'mira':{'design':{**raw['mira']['design'],
        'resonance':'hollow and deep','pace':'quick and alert','articulation':'soft consonants',
        'texture':'dense rough edge'},'nearby_role':'jon'}},contrast_done=['mira','jon'])
    count=Counter(calls)

    class Runtime:
        def __init__(self,*args):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def decide(self,*args):return {'choice':'keep'},{}

    monkeypatch.setattr(cast_dossier_repair,'Analysis',lambda *args,**kwargs:graph)
    monkeypatch.setattr(cast_analysis,'dossier_packets',lambda *args:packets)
    monkeypatch.setattr(cast_setup,'active',lambda *args:{'identity':profile})
    monkeypatch.setattr(cast_setup,'verified_recipe',lambda *args:(SimpleNamespace(context=4096),profile))
    monkeypatch.setattr(cast_setup,'verify_cache',lambda *args:None)
    monkeypatch.setattr(local_text,'LocalTextRuntime',Runtime)
    config={'analysis':{**receipt,'sha256':key(receipt)}}
    repaired=cast_dossier_repair.refresh(SimpleNamespace(root=tmp_path),
        Document('The quay','text','native-contrast-control',[]),config,'faithful-549',
        tmp_path/'repair.json',actor_roles=['mira'])
    actors=repaired['analysis']['actors']
    assert actors['profiles']==raw and cast_actor.contrast_current(actors)
    assert actors['contrasts']['mira']['design']==raw['mira']['design']
    assert calls==count and repaired['analysis']['profile']==profile


def test_native_actor_repair_reconsiders_only_newly_available_phrasing(portrayal,monkeypatch,tmp_path):
    from audiobook import cast_dossier_repair,cast_setup,local_text
    from audiobook.core import Document

    original_biographies=cast_persona.biographies
    def with_portrait(*args,**kwargs):
        for role,biography in original_biographies(*args,**kwargs):
            if role=='mira':
                biography=deepcopy(biography)
                biography['sections'].insert(0,{'topic':'archetype',
                    'text':'Mira maintains a jokey, fun-loving manner.',
                    'claims':[portrayal[5]['mira'][0]]})
            yield role,biography
    monkeypatch.setattr(cast_persona,'biographies',with_portrait)
    biographies=finish(portrayal)
    graph,packets,receipt,_,calls,_=portrayal
    current,_=cast_actor.project(graph.roles['mira'],biographies['mira'])
    assert current.get('phrasing_revision')==cast_actor.PHRASING_REVISION, (current,biographies['mira']['sections'])
    old={name:value for name,value in current.items() if name!='phrasing_revision'}
    row=receipt['actors']['profiles']['mira']
    assert row['input_sha256']==key(current)
    row['input_sha256']=key(old)
    receipt['actors'].pop('phrasing_revision',None)
    before=deepcopy(receipt['actors']['profiles'])
    count=Counter(calls)
    requested=[]
    def choose(runtime,projection,series=()):
        requested.append(projection['character'])
        return 'playful turns',{'scope':'phrasing only'}
    monkeypatch.setattr(cast_actor,'portrayal_gesture',choose)
    profile={'profile':'verified-model','context':4096}
    receipt['profile']=profile
    class Runtime:
        def __init__(self,*args):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
    monkeypatch.setattr(cast_dossier_repair,'Analysis',lambda *args,**kwargs:graph)
    monkeypatch.setattr(cast_analysis,'dossier_packets',lambda *args:packets)
    monkeypatch.setattr(cast_setup,'active',lambda *args:{'identity':profile})
    monkeypatch.setattr(cast_setup,'verified_recipe',lambda *args:(SimpleNamespace(context=4096),profile))
    monkeypatch.setattr(cast_setup,'verify_cache',lambda *args:None)
    monkeypatch.setattr(local_text,'LocalTextRuntime',Runtime)
    config={'analysis':{**receipt,'sha256':key(receipt)}}
    repaired=cast_dossier_repair.refresh(SimpleNamespace(root=tmp_path),
        Document('The quay','text','native-phrasing-control',[]),config,'faithful-549',
        tmp_path/'repair.json',actor_roles=['mira'])
    actors=repaired['analysis']['actors']
    assert requested==['Mira'] and calls==count
    assert actors['profiles']['jon']==before['jon']
    assert actors['profiles']['mira']['design']=={**before['mira']['design'],'gesture':'playful turns'}
    assert actors['profiles']['mira']['pronunciation']==before['mira']['pronunciation']
    assert actors['profiles']['mira']['observation']==before['mira']['observation']
    assert cast_actor.phrasing_current(actors) and repaired['analysis']['profile']==profile


def test_losing_the_last_claim_releases_the_stale_model_design(portrayal):
    analysis,packets,receipt,_,calls,ids=portrayal
    window=receipt['dossier']['packets'][packets[0]['id']]['windows']['all']
    window['claims']=[c for c in window['claims'] if c['id']==ids['mira'][1]]
    finish(portrayal)
    assert 'mira' in receipt['actors']['profiles']
    count=Counter(calls)
    packets[0]['check_claim_participant']=True
    after=finish(portrayal)
    assert after['mira']['claims']==[] and after['mira']['sections']==[]
    assert 'mira' not in receipt['actors']['profiles']
    assert calls==count
    # The ordinary sparse-source route can now propose an original voice.
    dossiers={'mira':{'spoken_words':4,'nearby_roles':[],'voice_fit_evidence':[
        {'dimension':'presentation','value':'feminine','scope':'reported_subject',
         'source':{'block':'tag','start':0,'end':8,'text':'the lady'}}]}}
    cast_actor.complete_source_portrayals(dossiers,analysis.roles,editorial_baseline=True)
    assert dossiers['mira']['actor_proposal']['profile']['placement']=='feminine'


def test_partial_new_portrait_resumes_without_rewriting_saved_text(portrayal):
    finish(portrayal)
    packets,receipt,calls=portrayal[1],portrayal[2],portrayal[4]
    packets[0]['check_claim_participant']=True

    class Interrupted(Exception):
        pass

    def interrupt(stage=None):
        if stage=='after_cast_persona':
            raise Interrupted

    with pytest.raises(Interrupted):
        finish(portrayal,interrupt)
    written=calls['archetype:Mira']
    result=finish(portrayal)
    assert calls['archetype:Mira']==written
    assert result['mira']['sections']
    assert all(receipt[name]['complete'] for name in ('dossier','actors','scenes'))
